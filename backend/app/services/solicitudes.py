from datetime import timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.models.solicitudes import Estado, Historial, SolicitudInicial
from app.schemas.solicitudes import ReciboSolicitud, SolicitudAlta
from app.services.enmascaramiento import proteger_mensaje


def registrar_solicitud(
    db: Session, alta: SolicitudAlta, id_registrador: UUID, clave: UUID
) -> tuple[ReciboSolicitud, bool]:
    mensaje, incluye_datos_enmascarados = proteger_mensaje(alta.msjOriginal)

    try:
        estado = db.scalar(
            select(Estado.id).where(
                Estado.categoria == "solicitud_inicial",
                Estado.nombre == "Ingresado",
                Estado.activo.is_(True),
            )
        )
        if estado is None:
            raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")

        solicitud = db.scalar(
            insert(SolicitudInicial)
            .values(
                id_proyecto=alta.idProyecto,
                id_usuario_registrado=id_registrador,
                nombre_reportante=alta.nombreReportante,
                funcion_reportante=alta.funcionReportante,
                msj_original=mensaje,
                id_estado=estado,
                clave_idempotencia=clave,
                incluye_datos_enmascarados=incluye_datos_enmascarados,
            )
            .on_conflict_do_nothing(constraint="uq_solicitud_registrador_clave")
            .returning(SolicitudInicial)
        )
        creada = solicitud is not None
        if creada:
            db.add(
                Historial(
                    id_solicitud_inicial=solicitud.id,
                    id_usuario=id_registrador,
                    tipo_accion="Ingreso",
                    fecha_accion=solicitud.fecha_registro,
                )
            )
        else:
            # Bajo READ COMMITTED, esta consulta ve el resultado de la transacción ganadora.
            solicitud = db.scalars(
                select(SolicitudInicial).where(
                    SolicitudInicial.id_usuario_registrado == id_registrador,
                    SolicitudInicial.clave_idempotencia == clave,
                )
            ).one()
            if (
                solicitud.id_proyecto != alta.idProyecto
                or solicitud.nombre_reportante != alta.nombreReportante
                or solicitud.funcion_reportante != alta.funcionReportante
                or solicitud.msj_original != mensaje
            ):
                raise APIError(
                    409,
                    "CLAVE_IDEMPOTENCIA_EN_CONFLICTO",
                    "La clave de idempotencia ya se usó para otra confirmación.",
                )

        recibo = ReciboSolicitud(
            id=solicitud.id,
            numero=solicitud.numero,
            idProyecto=solicitud.id_proyecto,
            fechaRegistro=solicitud.fecha_registro.astimezone(timezone.utc),
            incluyeDatosEnmascarados=solicitud.incluye_datos_enmascarados,
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.") from None
    except Exception:
        db.rollback()
        raise

    return recibo, creada
