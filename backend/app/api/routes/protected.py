from fastapi import APIRouter, Depends

from app.auth.dependencies import require_password_change_complete
from app.api.routes import projects, solicitudes

router = APIRouter(dependencies=[Depends(require_password_change_complete)])
router.include_router(projects.router)
router.include_router(solicitudes.router)
