from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_authenticated_context
from app.core.errors import APIError
from app.db.session import get_db
from app.models.auth import Organizacion, Proyecto, UsuarioProyecto, UsuarioRol

router = APIRouter(prefix="/api/proyectos", tags=["proyectos"])


def _authorized_projects_statement(user_id: UUID):
    assignment = exists(
        select(1).where(
            UsuarioProyecto.id_usuario == user_id,
            UsuarioProyecto.id_proyecto == Proyecto.id,
        )
    )
    organization_role = exists(
        select(1).where(
            UsuarioRol.id_usuario == user_id,
            UsuarioRol.id_organizacion == Proyecto.id_organizacion,
        )
    )
    active_organization = exists(
        select(1).where(
            Organizacion.id == Proyecto.id_organizacion,
            Organizacion.activo.is_(True),
        )
    )
    return select(Proyecto).where(
        Proyecto.activo.is_(True),
        assignment,
        organization_role,
        active_organization,
    )


@router.get("")
def list_projects(
    context: AuthContext = Depends(get_authenticated_context),
    db: Session = Depends(get_db),
) -> list[dict]:
    projects = db.scalars(
        _authorized_projects_statement(context.user.id).order_by(Proyecto.nombre)
    ).all()
    return [
        {"id": project.id, "nombre": project.nombre, "descripcion": project.descripcion}
        for project in projects
    ]


@router.get("/{project_id}")
def get_project(
    project_id: UUID,
    context: AuthContext = Depends(get_authenticated_context),
    db: Session = Depends(get_db),
) -> dict:
    project = db.scalar(
        _authorized_projects_statement(context.user.id).where(Proyecto.id == project_id)
    )
    if project is None:
        raise APIError(404, "PROYECTO_NO_ENCONTRADO", "El proyecto no existe.")
    return {"id": project.id, "nombre": project.nombre, "descripcion": project.descripcion}
