from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.models.solicitudes import Estado, Historial, SolicitudInicial
from app.models.wf04 import Aclaracion, Incidencia, Propuesta
from app.schemas.wf04 import AclaracionAlta, IncidenciaManual, PropuestaEditar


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

        solicitud = db.scalar(
            select(SolicitudInicial)
            .where(SolicitudInicial.id == id_solicitud)
            .with_for_update()
        )
        if solicitud is None:
            raise APIError(404, "SOLICITUD_NO_ENCONTRADA", "La solicitud no existe.")

        estado_solicitud = _estado_nombre(db, solicitud.id_estado)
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
