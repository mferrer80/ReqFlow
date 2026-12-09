from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.routes.projects import authorized_projects_statement
from app.auth.dependencies import AuthContext, require_password_change_complete
from app.core.errors import APIError
from app.db.session import get_db
from app.models.auth import Proyecto
from app.models.solicitudes import Estado, SolicitudInicial
from app.models.wf04 import Incidencia, Propuesta
from app.schemas.solicitudes import (
    DetalleSolicitud,
    ListadoSolicitudes,
    OpcionSolicitud,
    ReciboSolicitud,
    SolicitudAlta,
    SolicitudEnListado,
)
from app.services.solicitudes import registrar_solicitud

router = APIRouter(prefix="/api/solicitudes", tags=["solicitudes"])


def require_analista(
    contexto: Annotated[AuthContext, Depends(require_password_change_complete)],
) -> AuthContext:
    if not any(asignacion["rol"] == "Analista" for asignacion in contexto.roles):
        raise APIError(403, "ROL_NO_PERMITIDO", "Solo un Analista puede consultar sus solicitudes.")
    return contexto


def solicitudes_visibles(id_analista: UUID):
    proyectos = authorized_projects_statement(id_analista, required_role="Analista")
    return (
        select(
            SolicitudInicial.id,
            SolicitudInicial.numero,
            Proyecto.id.label("idProyecto"),
            Proyecto.nombre.label("proyecto"),
            Estado.id.label("idEstado"),
            Estado.nombre.label("estado"),
            SolicitudInicial.fecha_registro.label("fechaRegistro"),
        )
        .select_from(SolicitudInicial)
        .join(Proyecto, Proyecto.id == SolicitudInicial.id_proyecto)
        .join(Estado, Estado.id == SolicitudInicial.id_estado)
        .where(
            SolicitudInicial.id_usuario_registrado == id_analista,
            SolicitudInicial.id_proyecto.in_(proyectos.with_only_columns(Proyecto.id).correlate(None)),
        )
    )


@router.get("", response_model=ListadoSolicitudes)
def listar_mis_solicitudes(
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> ListadoSolicitudes:
    id_analista = contexto.user.id
    recuento_propuestas = (
        select(
            Propuesta.id_solicitud_inicial,
            func.count().label("total"),
            func.count().filter(Estado.nombre == "Pendiente").label("pendientes"),
        )
        .join(Estado, Estado.id == Propuesta.id_estado)
        .where(Estado.categoria == "propuesta")
        .group_by(Propuesta.id_solicitud_inicial)
        .subquery()
    )
    tiene_incidencia_manual = (
        select(Incidencia.id)
        .where(
            Incidencia.id_solicitud_inicial == SolicitudInicial.id,
            Incidencia.id_propuesta.is_(None),
        )
        .exists()
    )
    solicitudes = db.execute(
        solicitudes_visibles(id_analista)
        .outerjoin(
            recuento_propuestas, recuento_propuestas.c.id_solicitud_inicial == SolicitudInicial.id
        )
        .add_columns(
            SolicitudInicial.msj_original.label("descripcion"),
            func.coalesce(recuento_propuestas.c.total, 0).label("totalPropuestas"),
            func.coalesce(recuento_propuestas.c.pendientes, 0).label("propuestasPendientes"),
            tiene_incidencia_manual.label("tieneIncidenciaManual"),
        )
        .order_by(SolicitudInicial.fecha_registro.asc(), SolicitudInicial.numero.asc())
    ).mappings()
    proyectos = db.execute(
        authorized_projects_statement(id_analista, required_role="Analista")
        .with_only_columns(Proyecto.id, Proyecto.nombre)
        .order_by(Proyecto.nombre, Proyecto.id)
    ).mappings()
    estados = db.execute(
        select(Estado.id, Estado.nombre)
        .where(Estado.categoria == "solicitud_inicial")
        .order_by(Estado.nombre)
    ).mappings()
    return ListadoSolicitudes(
        solicitudes=[SolicitudEnListado(**fila) for fila in solicitudes],
        proyectos=[OpcionSolicitud(**fila) for fila in proyectos],
        estados=[OpcionSolicitud(**fila) for fila in estados],
    )


@router.get("/{id_solicitud}", response_model=DetalleSolicitud)
def consultar_mi_solicitud(
    id_solicitud: UUID,
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> DetalleSolicitud:
    solicitud = db.execute(
        solicitudes_visibles(contexto.user.id)
        .add_columns(
            SolicitudInicial.nombre_reportante.label("nombreReportante"),
            SolicitudInicial.funcion_reportante.label("funcionReportante"),
            SolicitudInicial.msj_original.label("msjOriginal"),
            SolicitudInicial.incluye_datos_enmascarados.label("incluyeDatosEnmascarados"),
        )
        .where(SolicitudInicial.id == id_solicitud)
    ).mappings().one_or_none()
    if solicitud is None:
        raise APIError(404, "SOLICITUD_NO_ENCONTRADA", "La solicitud no existe.")
    return DetalleSolicitud(**solicitud)


@router.post(
    "",
    response_model=ReciboSolicitud,
    status_code=201,
    responses={
        200: {"model": ReciboSolicitud, "description": "Recibo de una confirmación anterior"},
        401: {"description": "Sesión requerida o inválida"},
        403: {"description": "Origen, rol o sesión sin permiso de escritura"},
        404: {"description": "Proyecto inexistente o fuera del acceso efectivo"},
        409: {"description": "Clave de idempotencia usada para otra confirmación"},
        422: {"description": "Entrada o clave de idempotencia inválida"},
        500: {"description": "Error interno"},
    },
)
def crear_solicitud(
    alta: SolicitudAlta,
    respuesta: Response,
    clave: Annotated[UUID, Header(alias="Idempotency-Key")],
    contexto: Annotated[AuthContext, Depends(require_password_change_complete)],
    db: Annotated[Session, Depends(get_db)],
) -> ReciboSolicitud:
    if not any(asignacion["rol"] == "Analista" for asignacion in contexto.roles):
        raise APIError(403, "ROL_NO_PERMITIDO", "Solo un Analista puede registrar solicitudes.")

    registrador = contexto.user.id
    proyecto = db.scalar(
        authorized_projects_statement(registrador, required_role="Analista").where(
            Proyecto.id == alta.idProyecto
        )
    )
    if proyecto is None:
        raise APIError(404, "PROYECTO_NO_ENCONTRADO", "El proyecto no existe.")

    recibo, creada = registrar_solicitud(db, alta, registrador, clave)
    if not creada:
        respuesta.status_code = 200
    return recibo
