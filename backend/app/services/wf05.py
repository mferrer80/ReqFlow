from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.errors import APIError
from app.models.solicitudes import Estado, Historial
from app.models.wf04 import Incidencia
from app.models.wf05 import Resolucion, TipoTrabajo


ESTADO_REGISTRADA = "Registrada"
ESTADO_EN_CURSO = "En curso"
ESTADO_RESUELTA = "Resuelta"
ACCION_EN_CURSO = "Incidencia pasó a En curso"
ACCION_RESUELTA = "Incidencia resuelta"


def _estado_id(db: Session, nombre: str) -> UUID:
    estado_id = db.scalar(
        select(Estado.id).where(
            Estado.categoria == "incidencia",
            Estado.nombre == nombre,
            Estado.activo.is_(True),
        )
    )
    if estado_id is None:
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")
    return estado_id


def _estado_nombre(db: Session, estado_id: UUID) -> str:
    nombre = db.scalar(select(Estado.nombre).where(Estado.id == estado_id))
    if nombre is None:
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")
    return nombre


def _buscar_historial_clave(
    db: Session, id_usuario: UUID, clave: UUID
) -> Historial | None:
    return db.scalar(
        select(Historial).where(
            Historial.id_usuario == id_usuario,
            Historial.clave_idempotencia == clave,
        )
    )


def _bloquear_incidencia(db: Session, id_incidencia: UUID) -> Incidencia:
    incidencia = db.scalar(
        select(Incidencia)
        .where(Incidencia.id == id_incidencia)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if incidencia is None:
        raise APIError(
            404, "INCIDENCIA_NO_ENCONTRADA", "La incidencia no existe."
        )
    return incidencia


def _conflicto_clave() -> APIError:
    return APIError(
        409,
        "CLAVE_IDEMPOTENCIA_EN_CONFLICTO",
        "La clave de idempotencia ya se usó para otra operación.",
    )


def _conflicto_transicion() -> APIError:
    return APIError(
        409,
        "TRANSICION_ESTADO_INVALIDA",
        "La incidencia no admite esta transición desde su estado actual.",
    )


def _evento_reproducible(
    evento: Historial | None,
    *,
    id_incidencia: UUID,
    accion: str,
    id_estado_nuevo: UUID,
) -> bool:
    return (
        evento is not None
        and evento.id_incidencia == id_incidencia
        and evento.tipo_accion == accion
        and evento.id_estado_nuevo == id_estado_nuevo
    )


def cambiar_a_en_curso(
    db: Session, id_incidencia: UUID, id_usuario: UUID, clave: UUID
) -> tuple[Historial, bool]:
    id_estado_en_curso = _estado_id(db, ESTADO_EN_CURSO)
    try:
        evento = _buscar_historial_clave(db, id_usuario, clave)
        if evento is not None:
            if not _evento_reproducible(
                evento,
                id_incidencia=id_incidencia,
                accion=ACCION_EN_CURSO,
                id_estado_nuevo=id_estado_en_curso,
            ):
                raise _conflicto_clave()
            db.commit()
            return evento, False

        incidencia = _bloquear_incidencia(db, id_incidencia)
        # A concurrent request may have committed the same idempotency key while
        # this request was waiting for the row lock.
        evento = _buscar_historial_clave(db, id_usuario, clave)
        if evento is not None:
            if not _evento_reproducible(
                evento,
                id_incidencia=id_incidencia,
                accion=ACCION_EN_CURSO,
                id_estado_nuevo=id_estado_en_curso,
            ):
                raise _conflicto_clave()
            db.commit()
            return evento, False

        estado_actual = _estado_nombre(db, incidencia.id_estado)
        if estado_actual != ESTADO_REGISTRADA:
            raise _conflicto_transicion()

        estado_anterior = incidencia.id_estado
        incidencia.id_estado = id_estado_en_curso
        evento = Historial(
            id_solicitud_inicial=incidencia.id_solicitud_inicial,
            id_usuario=id_usuario,
            id_incidencia=incidencia.id,
            clave_idempotencia=clave,
            tipo_accion=ACCION_EN_CURSO,
            fecha_accion=utc_now(),
            id_estado_anterior=estado_anterior,
            id_estado_nuevo=id_estado_en_curso,
        )
        db.add(evento)
        db.commit()
        return evento, True
    except IntegrityError:
        db.rollback()
        evento = _buscar_historial_clave(db, id_usuario, clave)
        if _evento_reproducible(
            evento,
            id_incidencia=id_incidencia,
            accion=ACCION_EN_CURSO,
            id_estado_nuevo=id_estado_en_curso,
        ):
            return evento, False
        raise _conflicto_clave() from None
    except APIError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.") from None


def _resolucion_existente(db: Session, id_incidencia: UUID) -> Resolucion | None:
    return db.scalar(
        select(Resolucion).where(Resolucion.id_incidencia == id_incidencia)
    )


def _resolucion_reproducible(
    db: Session,
    evento: Historial | None,
    *,
    id_incidencia: UUID,
    id_usuario: UUID,
    clave: UUID,
    solucion: str,
    id_tipo_trabajo: UUID,
) -> Resolucion | None:
    if (
        evento is None
        or evento.id_usuario != id_usuario
        or evento.clave_idempotencia != clave
        or evento.id_incidencia != id_incidencia
        or evento.tipo_accion != ACCION_RESUELTA
    ):
        return None
    resolucion = _resolucion_existente(db, id_incidencia)
    if (
        resolucion is None
        or resolucion.descripcion != solucion
        or resolucion.id_tipo_trabajo != id_tipo_trabajo
    ):
        return None
    return resolucion


def registrar_resolucion(
    db: Session,
    id_incidencia: UUID,
    id_usuario: UUID,
    clave: UUID,
    solucion: str,
    id_tipo_trabajo: UUID,
) -> tuple[Resolucion, bool]:
    try:
        evento = _buscar_historial_clave(db, id_usuario, clave)
        if evento is not None:
            resolucion = _resolucion_reproducible(
                db,
                evento,
                id_incidencia=id_incidencia,
                id_usuario=id_usuario,
                clave=clave,
                solucion=solucion,
                id_tipo_trabajo=id_tipo_trabajo,
            )
            if resolucion is None:
                raise _conflicto_clave()
            db.commit()
            return resolucion, False

        incidencia = _bloquear_incidencia(db, id_incidencia)
        # Recheck after acquiring the row lock so concurrent retries with the
        # same key return the one committed result.
        evento = _buscar_historial_clave(db, id_usuario, clave)
        if evento is not None:
            resolucion = _resolucion_reproducible(
                db,
                evento,
                id_incidencia=id_incidencia,
                id_usuario=id_usuario,
                clave=clave,
                solucion=solucion,
                id_tipo_trabajo=id_tipo_trabajo,
            )
            if resolucion is None:
                raise _conflicto_clave()
            db.commit()
            return resolucion, False

        tipo_trabajo = db.scalar(
            select(TipoTrabajo).where(
                TipoTrabajo.id == id_tipo_trabajo,
                TipoTrabajo.activo.is_(True),
            )
        )
        if tipo_trabajo is None:
            raise APIError(
                422,
                "TIPO_TRABAJO_INVALIDO",
                "El tipo de trabajo no existe o no está activo.",
            )

        estado_actual = _estado_nombre(db, incidencia.id_estado)
        if estado_actual not in {ESTADO_REGISTRADA, ESTADO_EN_CURSO}:
            raise _conflicto_transicion()

        if _resolucion_existente(db, incidencia.id) is not None:
            raise _conflicto_transicion()

        id_estado_resuelta = _estado_id(db, ESTADO_RESUELTA)
        estado_anterior = incidencia.id_estado
        incidencia.id_estado = id_estado_resuelta

        resolucion = Resolucion(
            id_incidencia=incidencia.id,
            id_usuario=id_usuario,
            descripcion=solucion,
            id_tipo_trabajo=tipo_trabajo.id,
        )
        evento = Historial(
            id_solicitud_inicial=incidencia.id_solicitud_inicial,
            id_usuario=id_usuario,
            id_incidencia=incidencia.id,
            clave_idempotencia=clave,
            tipo_accion=ACCION_RESUELTA,
            fecha_accion=utc_now(),
            id_estado_anterior=estado_anterior,
            id_estado_nuevo=id_estado_resuelta,
        )
        db.add_all([resolucion, evento])
        db.commit()
        return resolucion, True
    except IntegrityError:
        db.rollback()
        evento = _buscar_historial_clave(db, id_usuario, clave)
        resolucion = _resolucion_reproducible(
            db,
            evento,
            id_incidencia=id_incidencia,
            id_usuario=id_usuario,
            clave=clave,
            solucion=solucion,
            id_tipo_trabajo=id_tipo_trabajo,
        )
        if resolucion is not None:
            return resolucion, False
        raise _conflicto_transicion() from None
    except APIError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.") from None
