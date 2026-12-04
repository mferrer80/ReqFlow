from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_authenticated_context
from app.core.errors import APIError
from app.db.session import get_db
from app.models.auth import Organizacion, Proyecto, Rol, UsuarioProyecto, UsuarioRol

router = APIRouter(prefix="/api/proyectos", tags=["proyectos"])


def authorized_projects_statement(user_id: UUID, *, required_role: str | None = None):
    assignment = exists(
        select(1).where(
            UsuarioProyecto.id_usuario == user_id,
            UsuarioProyecto.id_proyecto == Proyecto.id,
        )
    )
    organization_role = select(1).select_from(UsuarioRol).where(
        UsuarioRol.id_usuario == user_id,
        UsuarioRol.id_organizacion == Proyecto.id_organizacion,
    )
    if required_role is not None:
        organization_role = organization_role.join(Rol, Rol.id == UsuarioRol.id_rol).where(
            Rol.nombre == required_role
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
        organization_role.exists(),
        active_organization,
    )


@router.get("")
def list_projects(
    context: AuthContext = Depends(get_authenticated_context),
    db: Session = Depends(get_db),
    solo_analista: bool = Query(False, alias="soloAnalista"),
) -> list[dict]:
    projects = db.scalars(
        authorized_projects_statement(
            context.user.id, required_role="Analista" if solo_analista else None
        ).order_by(Proyecto.nombre)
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
        authorized_projects_statement(context.user.id).where(Proyecto.id == project_id)
    )
    if project is None:
        raise APIError(404, "PROYECTO_NO_ENCONTRADO", "El proyecto no existe.")
    return {"id": project.id, "nombre": project.nombre, "descripcion": project.descripcion}
