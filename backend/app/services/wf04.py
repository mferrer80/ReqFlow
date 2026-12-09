from datetime import timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.errors import APIError
from app.models.auth import Organizacion, Proyecto
from app.models.solicitudes import Estado, Historial, SolicitudInicial
from app.models.wf04 import Aclaracion, Incidencia, Propuesta
from app.schemas.wf04 import AclaracionAlta, IncidenciaManual, LotePropuestasGeneradas, PropuestaEditar
from app.services import groq
from app.services.enmascaramiento import proteger_mensaje


ANALISIS_EN_CURSO = "Análisis iniciado"
ANALISIS_COMPLETADO = "Análisis completado"
ANALISIS_FALLO_RECUPERABLE = "Análisis fallido recuperable"
ANALISIS_FALLO_DEFINITIVO = "Análisis fallido definitivo"
DURACION_RESERVA_ANALISIS = timedelta(seconds=groq.TIEMPO_MAXIMO_GROQ + 20)
MAX_INTENTOS_ANALISIS = 2
RESULTADOS_ANALISIS = (
    ANALISIS_COMPLETADO, ANALISIS_FALLO_RECUPERABLE, ANALISIS_FALLO_DEFINITIVO
)


def _estado_id(db: Session, categoria: str, nombre: str) -> UUID:
    estado_id = db.scalar(
        select(Estado.id).where(
            Estado.categoria == categoria,
            Estado.nombre == nombre,
            Estado.activo.is_(True),
        )
    )
    if estado_id is None:
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")
    return estado_id


def _estado_nombre(db: Session, estado_id: UUID) -> str | None:
    return db.scalar(select(Estado.nombre).where(Estado.id == estado_id))


def _buscar_historial_clave(db: Session, id_usuario: UUID, clave: UUID) -> Historial | None:
    return db.scalar(
        select(Historial).where(
            Historial.id_usuario == id_usuario,
            Historial.clave_idempotencia == clave,
        )
    )


def _clave_en_conflicto() -> APIError:
    return APIError(
        409,
        "CLAVE_IDEMPOTENCIA_EN_CONFLICTO",
        "La clave de idempotencia ya se usó para otra operación.",
    )


def _bloquear_solicitud(db: Session, id_solicitud: UUID) -> SolicitudInicial:
    solicitud = db.scalar(
        select(SolicitudInicial)
        .where(SolicitudInicial.id == id_solicitud)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if solicitud is None:
        raise APIError(404, "SOLICITUD_NO_ENCONTRADA", "La solicitud no existe.")
    return solicitud


def _reserva_vencida(intento: Historial) -> bool:
    inicio = intento.fecha_accion
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=timezone.utc)
    return inicio + DURACION_RESERVA_ANALISIS <= utc_now()


def _recuperar_analisis_vencido(db: Session, solicitud: SolicitudInicial) -> bool:
    intento = db.scalar(
        select(Historial)
        .where(
            Historial.id_solicitud_inicial == solicitud.id,
            Historial.tipo_accion == ANALISIS_EN_CURSO,
        )
        .order_by(Historial.fecha_accion.desc())
        .limit(1)
    )
    if intento is not None:
        if not _reserva_vencida(intento):
            return False
        intento.tipo_accion = ANALISIS_FALLO_RECUPERABLE
    solicitud.id_estado = _estado_id(db, "solicitud_inicial", "Análisis fallido")
    return True


def _reservar_analisis(
    db: Session, id_solicitud: UUID, id_usuario: UUID, clave: UUID
) -> tuple[UUID, str] | None:
    recuperado = False
    try:
        solicitud = _bloquear_solicitud(db, id_solicitud)
        estado = _estado_nombre(db, solicitud.id_estado)
        if estado == "En análisis" and _recuperar_analisis_vencido(db, solicitud):
            db.flush()
            recuperado = True
            estado = "Análisis fallido"
        anterior = _buscar_historial_clave(db, id_usuario, clave)
        if anterior is not None:
            if anterior.id_solicitud_inicial != id_solicitud or anterior.tipo_accion not in (
                ANALISIS_EN_CURSO, *RESULTADOS_ANALISIS
            ):
                raise _clave_en_conflicto()
            if anterior.tipo_accion == ANALISIS_COMPLETADO:
                db.commit()
                return None
            if anterior.tipo_accion != ANALISIS_EN_CURSO:
                raise APIError(
                    409, "INTENTO_ANALISIS_FINALIZADO",
                    "Ese intento ya finalizó. Usá una clave nueva si el análisis admite un reintento.",
                )

        if estado == "En análisis":
            raise APIError(409, "ANALISIS_EN_CURSO", "La solicitud ya se está analizando.")
        acciones = db.scalars(
            select(Historial.tipo_accion).where(
                Historial.id_solicitud_inicial == id_solicitud,
                Historial.tipo_accion.in_(RESULTADOS_ANALISIS),
            ).limit(MAX_INTENTOS_ANALISIS)
        ).all()
        if ANALISIS_COMPLETADO in acciones:
            raise APIError(409, "ANALISIS_YA_REALIZADO", "La solicitud ya fue analizada.")
        if estado not in {"Ingresado", "Análisis fallido"}:
            raise APIError(
                409, "ANALISIS_NO_PERMITIDO", "El estado de la solicitud no permite el análisis."
            )
        if len(acciones) >= MAX_INTENTOS_ANALISIS or ANALISIS_FALLO_DEFINITIVO in acciones:
            raise APIError(
                409, "ANALISIS_SIN_REINTENTOS",
                "No quedan reintentos de análisis. Podés continuar con el registro manual.",
            )
        existente = db.scalar(
            select(Propuesta.id)
            .where(Propuesta.id_solicitud_inicial == id_solicitud)
            .limit(1)
        )
        if existente is not None:
            raise APIError(409, "ANALISIS_YA_REALIZADO", "La solicitud ya tiene propuestas.")

        autoriza_ia_externa = db.scalar(
            select(Organizacion.autoriza_ia_externa)
            .join(Proyecto, Proyecto.id_organizacion == Organizacion.id)
            .where(Proyecto.id == solicitud.id_proyecto)
        )
        if not autoriza_ia_externa:
            raise groq.ErrorGroq(
                403,
                "IA_DESHABILITADA",
                "La organización no autorizó el análisis externo.",
            )

        groq.verificar_configuracion()
        texto, _ = proteger_mensaje(solicitud.msj_original)
        solicitud.id_estado = _estado_id(db, "solicitud_inicial", "En análisis")
        intento = Historial(
            id_solicitud_inicial=id_solicitud,
            id_usuario=id_usuario,
            clave_idempotencia=clave,
            tipo_accion=ANALISIS_EN_CURSO,
            fecha_accion=utc_now(),
        )
        db.add(intento)
        db.flush()
        id_intento = intento.id
        db.commit()
        return id_intento, texto
    except IntegrityError:
        db.rollback()
        if _buscar_historial_clave(db, id_usuario, clave) is not None:
            raise _clave_en_conflicto() from None
        raise
    except APIError:
        if recuperado:
            db.commit()
        else:
            db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def _cerrar_analisis(
    db: Session,
    id_solicitud: UUID,
    id_intento: UUID,
    lote: LotePropuestasGeneradas | None = None,
    *,
    recuperable: bool = True,
) -> None:
    try:
        solicitud = _bloquear_solicitud(db, id_solicitud)
        intento = db.get(Historial, id_intento, populate_existing=True)
        if (
            intento is None
            or intento.tipo_accion != ANALISIS_EN_CURSO
            or _estado_nombre(db, solicitud.id_estado) != "En análisis"
        ):
            raise APIError(
                409, "ANALISIS_VENCIDO", "El intento de análisis ya no está vigente."
            )
        if _reserva_vencida(intento):
            intento.tipo_accion = ANALISIS_FALLO_RECUPERABLE
            solicitud.id_estado = _estado_id(db, "solicitud_inicial", "Análisis fallido")
            db.commit()
            raise APIError(409, "ANALISIS_VENCIDO", "El intento de análisis ya no está vigente.")

        if lote is None:
            intento.tipo_accion = (
                ANALISIS_FALLO_RECUPERABLE if recuperable else ANALISIS_FALLO_DEFINITIVO
            )
            estado = "Análisis fallido"
        else:
            if lote.propuestas:
                pendiente = _estado_id(db, "propuesta", "Pendiente")
                db.add_all([
                    Propuesta(
                        id_solicitud_inicial=id_solicitud,
                        titulo=propuesta.titulo,
                        tipo=propuesta.tipo,
                        descripcion=propuesta.descripcion,
                        preguntas_sugeridas=propuesta.preguntasSugeridas,
                        id_estado=pendiente,
                        version=1,
                    )
                    for propuesta in lote.propuestas
                ])
            intento.tipo_accion = ANALISIS_COMPLETADO
            estado = "En revisión"
        solicitud.id_estado = _estado_id(db, "solicitud_inicial", estado)
        db.commit()
    except Exception:
        db.rollback()
        raise


def analizar_solicitud(db: Session, id_solicitud: UUID, id_usuario: UUID, clave: UUID) -> bool:
    reserva = _reservar_analisis(db, id_solicitud, id_usuario, clave)
    if reserva is None:
        return False

    id_intento, texto = reserva
    try:
        lote = groq.generar_propuestas(texto)
    except groq.ErrorGroq as error:
        _cerrar_analisis(db, id_solicitud, id_intento, recuperable=error.recuperable)
        raise

    try:
        _cerrar_analisis(db, id_solicitud, id_intento, lote)
    except SQLAlchemyError:
        try:
            _cerrar_analisis(db, id_solicitud, id_intento)
        except (APIError, SQLAlchemyError):
            # Si no se puede cerrar, la reserva vence y permite recuperar la solicitud.
            pass
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.") from None
    return bool(lote.propuestas)


def _propuesta_ya_decidida() -> APIError:
    return APIError(
        409,
        "PROPUESTA_YA_DECIDIDA",
        "La propuesta ya fue decidida y no se puede modificar.",
    )


def _conflicto_edicion() -> APIError:
    return APIError(
        409,
        "CONFLICTO_EDICION",
        "La propuesta cambió desde que la consultaste. Actualizá los datos antes de continuar.",
    )


def _check_clave_propuesta(
    historial: Historial | None,
    *,
    id_propuesta: UUID,
    accion: str,
) -> bool:
    if historial is None:
        return False
    if historial.id_propuesta == id_propuesta and historial.tipo_accion == accion:
        return True
    raise _clave_en_conflicto()


def editar_propuesta(
    db: Session,
    id_propuesta: UUID,
    id_usuario: UUID,
    edicion: PropuestaEditar,
) -> Propuesta:
    try:
        propuesta = db.scalar(
            select(Propuesta).where(Propuesta.id == id_propuesta).with_for_update()
        )
        if propuesta is None:
            raise APIError(404, "PROPUESTA_NO_ENCONTRADA", "La propuesta no existe.")
        if _estado_nombre(db, propuesta.id_estado) != "Pendiente":
            raise _propuesta_ya_decidida()
        if propuesta.version != edicion.version:
            raise _conflicto_edicion()

        cambios = edicion.model_dump(exclude_unset=True, exclude={"version"})
        nombres = {
            "titulo": "titulo",
            "tipo": "tipo",
            "descripcion": "descripcion",
            "preguntasSugeridas": "preguntas_sugeridas",
        }
        for campo, valor in cambios.items():
            setattr(propuesta, nombres[campo], valor)
        propuesta.version += 1
        db.add(
            Historial(
                id_solicitud_inicial=propuesta.id_solicitud_inicial,
                id_usuario=id_usuario,
                id_propuesta=propuesta.id,
                tipo_accion="Propuesta editada",
            )
        )
        db.commit()
        return propuesta
    except Exception:
        db.rollback()
        raise


def confirmar_propuesta(
    db: Session,
    id_propuesta: UUID,
    id_usuario: UUID,
    version: int,
    clave: UUID,
) -> tuple[Incidencia, bool]:
    try:
        historial_clave = _buscar_historial_clave(db, id_usuario, clave)
        if _check_clave_propuesta(
            historial_clave,
            id_propuesta=id_propuesta,
            accion="Propuesta confirmada",
        ):
            incidencia = db.scalar(
                select(Incidencia).where(Incidencia.id_propuesta == id_propuesta)
            )
            if incidencia is None:
                raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")
            db.commit()
            return incidencia, False

        id_solicitud = db.scalar(
            select(Propuesta.id_solicitud_inicial).where(Propuesta.id == id_propuesta)
        )
        if id_solicitud is None:
            raise APIError(404, "PROPUESTA_NO_ENCONTRADA", "La propuesta no existe.")

        solicitud = db.scalar(
            select(SolicitudInicial)
            .where(SolicitudInicial.id == id_solicitud)
            .with_for_update()
        )
        propuesta = db.scalar(
            select(Propuesta).where(Propuesta.id == id_propuesta).with_for_update()
        )
        if solicitud is None or propuesta is None:
            raise APIError(404, "PROPUESTA_NO_ENCONTRADA", "La propuesta no existe.")

        estado_actual = _estado_nombre(db, propuesta.id_estado)
        if estado_actual == "Confirmada":
            incidencia = db.scalar(
                select(Incidencia).where(Incidencia.id_propuesta == propuesta.id)
            )
            if incidencia is None:
                raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")
            db.commit()
            return incidencia, False
        if estado_actual != "Pendiente":
            raise _propuesta_ya_decidida()
        if propuesta.version != version:
            raise _conflicto_edicion()

        incidencia = Incidencia(
            id_solicitud_inicial=solicitud.id,
            id_propuesta=propuesta.id,
            titulo=propuesta.titulo,
            tipo=propuesta.tipo,
            descripcion=propuesta.descripcion,
            id_estado=_estado_id(db, "incidencia", "Registrada"),
            id_responsable=id_usuario,
        )
        propuesta.id_estado = _estado_id(db, "propuesta", "Confirmada")
        propuesta.version += 1
        db.add(incidencia)
        db.flush()
        db.add(
            Historial(
                id_solicitud_inicial=solicitud.id,
                id_usuario=id_usuario,
                id_propuesta=propuesta.id,
                id_incidencia=incidencia.id,
                clave_idempotencia=clave,
                tipo_accion="Propuesta confirmada",
                id_estado_nuevo=incidencia.id_estado,
            )
        )
        _actualizar_estado_revision(db, solicitud)
        db.commit()
        return incidencia, True
    except IntegrityError:
        db.rollback()
        incidencia = db.scalar(
            select(Incidencia).where(Incidencia.id_propuesta == id_propuesta)
        )
        if incidencia is not None:
            return incidencia, False
        raise _clave_en_conflicto() from None
    except Exception:
        db.rollback()
        raise


def descartar_propuesta(
    db: Session,
    id_propuesta: UUID,
    id_usuario: UUID,
    version: int,
    clave: UUID,
) -> bool:
    try:
        historial_clave = _buscar_historial_clave(db, id_usuario, clave)
        if _check_clave_propuesta(
            historial_clave,
            id_propuesta=id_propuesta,
            accion="Propuesta descartada",
        ):
            db.commit()
            return False

        id_solicitud = db.scalar(
            select(Propuesta.id_solicitud_inicial).where(Propuesta.id == id_propuesta)
        )
        if id_solicitud is None:
            raise APIError(404, "PROPUESTA_NO_ENCONTRADA", "La propuesta no existe.")
        solicitud = db.scalar(
            select(SolicitudInicial)
            .where(SolicitudInicial.id == id_solicitud)
            .with_for_update()
        )
        propuesta = db.scalar(
            select(Propuesta).where(Propuesta.id == id_propuesta).with_for_update()
        )
        if solicitud is None or propuesta is None:
            raise APIError(404, "PROPUESTA_NO_ENCONTRADA", "La propuesta no existe.")

        estado_actual = _estado_nombre(db, propuesta.id_estado)
        if estado_actual == "Descartada":
            db.commit()
            return False
        if estado_actual != "Pendiente":
            raise _propuesta_ya_decidida()
        if propuesta.version != version:
            raise _conflicto_edicion()

        propuesta.id_estado = _estado_id(db, "propuesta", "Descartada")
        propuesta.version += 1
        db.add(
            Historial(
                id_solicitud_inicial=solicitud.id,
                id_usuario=id_usuario,
                id_propuesta=propuesta.id,
                clave_idempotencia=clave,
                tipo_accion="Propuesta descartada",
            )
        )
        db.flush()
        _actualizar_estado_revision(db, solicitud)
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        historial = _buscar_historial_clave(db, id_usuario, clave)
        if (
            historial is not None
            and historial.id_propuesta == id_propuesta
            and historial.tipo_accion == "Propuesta descartada"
        ):
            return False
        raise _clave_en_conflicto() from None
    except Exception:
        db.rollback()
        raise


def _actualizar_estado_revision(db: Session, solicitud: SolicitudInicial) -> None:
    pendientes = db.scalar(
        select(Propuesta.id)
        .where(
            Propuesta.id_solicitud_inicial == solicitud.id,
            Propuesta.id_estado == _estado_id(db, "propuesta", "Pendiente"),
        )
        .limit(1)
    )
    nombre_estado = "En revisión" if pendientes is not None else "Revisión finalizada"
    solicitud.id_estado = _estado_id(db, "solicitud_inicial", nombre_estado)


def registrar_incidencia_manual(
    db: Session,
    id_solicitud: UUID,
    id_usuario: UUID,
    clave: UUID,
    alta: IncidenciaManual,
) -> tuple[Incidencia, bool]:
    try:
        historial_clave = _buscar_historial_clave(db, id_usuario, clave)
        if historial_clave is not None:
            if (
                historial_clave.tipo_accion != "Incidencia manual registrada"
                or historial_clave.id_solicitud_inicial != id_solicitud
                or historial_clave.id_incidencia is None
            ):
                raise _clave_en_conflicto()
            existente = db.get(Incidencia, historial_clave.id_incidencia)
            if existente is None or not _mismo_contenido_incidencia(existente, alta):
                raise _clave_en_conflicto()
            db.commit()
            return existente, False

        solicitud = _bloquear_solicitud(db, id_solicitud)
        estado_solicitud = _estado_nombre(db, solicitud.id_estado)
        if estado_solicitud == "En análisis" and _recuperar_analisis_vencido(db, solicitud):
            estado_solicitud = "Análisis fallido"
        if estado_solicitud == "Revisión finalizada":
            raise APIError(
                409,
                "REVISION_FINALIZADA",
                "La revisión de esta solicitud ya finalizó.",
            )
        if estado_solicitud not in {"Ingresado", "Análisis fallido", "En revisión"}:
            raise APIError(
                409,
                "CONTINUIDAD_MANUAL_NO_PERMITIDA",
                "La solicitud no está disponible para el registro manual.",
            )
        pendiente = db.scalar(
            select(Propuesta.id)
            .where(
                Propuesta.id_solicitud_inicial == solicitud.id,
                Propuesta.id_estado == _estado_id(db, "propuesta", "Pendiente"),
            )
            .limit(1)
        )
        if pendiente is not None:
            raise APIError(
                409,
                "PROPUESTAS_PENDIENTES",
                "Decidí las propuestas pendientes antes de registrar una incidencia manual.",
            )

        incidencia = Incidencia(
            id_solicitud_inicial=solicitud.id,
            titulo=alta.titulo,
            tipo=alta.tipo,
            descripcion=alta.descripcion,
            id_estado=_estado_id(db, "incidencia", "Registrada"),
            prioridad=alta.prioridad,
            id_responsable=id_usuario,
        )
        db.add(incidencia)
        db.flush()
        solicitud.id_estado = _estado_id(db, "solicitud_inicial", "Revisión finalizada")
        db.add(
            Historial(
                id_solicitud_inicial=solicitud.id,
                id_usuario=id_usuario,
                id_incidencia=incidencia.id,
                clave_idempotencia=clave,
                tipo_accion="Incidencia manual registrada",
                id_estado_nuevo=incidencia.id_estado,
            )
        )
        db.commit()
        return incidencia, True
    except IntegrityError:
        db.rollback()
        historial = _buscar_historial_clave(db, id_usuario, clave)
        if (
            historial is not None
            and historial.tipo_accion == "Incidencia manual registrada"
            and historial.id_solicitud_inicial == id_solicitud
            and historial.id_incidencia is not None
        ):
            existente = db.get(Incidencia, historial.id_incidencia)
            if existente is not None and _mismo_contenido_incidencia(existente, alta):
                return existente, False
        raise _clave_en_conflicto() from None
    except Exception:
        db.rollback()
        raise


def _mismo_contenido_incidencia(incidencia: Incidencia, alta: IncidenciaManual) -> bool:
    return (
        incidencia.titulo == alta.titulo
        and incidencia.tipo == alta.tipo
        and incidencia.descripcion == alta.descripcion
        and incidencia.prioridad == alta.prioridad
    )


def agregar_aclaracion(
    db: Session,
    id_solicitud: UUID,
    id_usuario: UUID,
    alta: AclaracionAlta,
) -> Aclaracion:
    try:
        solicitud = db.get(SolicitudInicial, id_solicitud)
        if solicitud is None:
            raise APIError(404, "SOLICITUD_NO_ENCONTRADA", "La solicitud no existe.")
        aclaracion = Aclaracion(
            id_solicitud_inicial=id_solicitud,
            id_usuario=id_usuario,
            texto=alta.texto,
        )
        db.add(aclaracion)
        db.flush()
        db.add(
            Historial(
                id_solicitud_inicial=id_solicitud,
                id_usuario=id_usuario,
                tipo_accion="Aclaración agregada",
            )
        )
        db.commit()
        return aclaracion
    except Exception:
        db.rollback()
        raise
