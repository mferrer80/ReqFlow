from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.orm import Session

from app.api.routes.projects import authorized_projects_statement
from app.auth.dependencies import AuthContext, require_password_change_complete
from app.core.errors import APIError
from app.db.session import get_db
from app.models.auth import Proyecto
from app.schemas.solicitudes import ReciboSolicitud, SolicitudAlta
from app.services.solicitudes import registrar_solicitud

router = APIRouter(prefix="/api/solicitudes", tags=["solicitudes"])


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
