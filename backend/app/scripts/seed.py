from __future__ import annotations

import argparse
import os
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.crypto import hash_password
from app.core.clock import utc_now
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.auth import Organizacion, Proyecto, Rol, Usuario, UsuarioProyecto, UsuarioRol


SEED_PASSWORD_VARIABLES = {
    "analista_a": "SEED_ANALISTA_A_PASSWORD",
    "analista_b": "SEED_ANALISTA_B_PASSWORD",
    "analista_inactivo": "SEED_ANALISTA_INACTIVO_PASSWORD",
    "analista_temporal": "SEED_ANALISTA_TEMPORAL_PASSWORD",
}
DEMO_PASSWORD_VARIABLES = {
    "administrador": "SEED_ADMINISTRADOR_PASSWORD",
    "solicitante": "SEED_SOLICITANTE_PASSWORD",
}


def required_seed_passwords(
    environ: dict[str, str] | None = None, *, demo: bool = False
) -> dict[str, str]:
    values = os.environ if environ is None else environ
    variables = SEED_PASSWORD_VARIABLES | DEMO_PASSWORD_VARIABLES if demo else SEED_PASSWORD_VARIABLES
    missing = [name for name in variables.values() if not values.get(name, "").strip()]
    if missing:
        raise RuntimeError("Faltan variables de contraseña para el seed: " + ", ".join(missing))
    passwords = {key: values[name] for key, name in variables.items()}
    too_short = [
        variables[key]
        for key, password in passwords.items()
        if len(password) < settings.password_min_length
    ]
    if too_short:
        raise RuntimeError(
            "Las contraseñas de seed deben respetar PASSWORD_MIN_LENGTH: "
            + ", ".join(too_short)
        )
    return passwords


def _get_or_create_role(db: Session, name: str) -> Rol:
    role = db.scalar(select(Rol).where(Rol.nombre == name))
    if role is None:
        role = Rol(nombre=name)
        db.add(role)
        db.flush()
    return role


def _get_or_create_project(
    db: Session, organization: Organizacion, name: str, description: str
) -> Proyecto:
    project = db.scalar(
        select(Proyecto).where(
            Proyecto.id_organizacion == organization.id,
            Proyecto.nombre == name,
        )
    )
    if project is None:
        project = Proyecto(
            id_organizacion=organization.id,
            nombre=name,
            descripcion=description,
            activo=True,
        )
        db.add(project)
        db.flush()
    return project


def _get_or_create_user(
    db: Session,
    *,
    email: str,
    name: str,
    surname: str,
    password: str,
    active: bool,
    temporary: bool = False,
    now: datetime,
) -> Usuario:
    user = db.scalar(select(Usuario).where(Usuario.email == email))
    if user is None:
        user = Usuario(
            nombre=name,
            apellido=surname,
            email=email,
            password_hash=hash_password(password),
            activo=active,
            debe_cambiar_password=temporary,
            password_temporal_vence=(
                now + timedelta(hours=settings.password_temporary_ttl_hours)
                if temporary
                else None
            ),
        )
        db.add(user)
        db.flush()
    return user


def _ensure_user_role(db: Session, user: Usuario, role: Rol, organization: Organizacion) -> None:
    assignment = db.get(UsuarioRol, (user.id, role.id, organization.id))
    if assignment is None:
        db.add(
            UsuarioRol(
                id_usuario=user.id,
                id_rol=role.id,
                id_organizacion=organization.id,
            )
        )


def _ensure_project_assignment(db: Session, user: Usuario, project: Proyecto) -> None:
    assignment = db.get(UsuarioProyecto, (user.id, project.id))
    if assignment is None:
        db.add(UsuarioProyecto(id_usuario=user.id, id_proyecto=project.id))


def seed_data(
    db: Session,
    passwords: dict[str, str],
    *,
    now: datetime | None = None,
    demo: bool = False,
    authorize_external_ai: bool | None = None,
) -> None:
    """Create demo data, with an optional explicit change to the demo org's IA setting."""
    seed_time = now or utc_now()
    organization = db.scalar(
        select(Organizacion).where(Organizacion.nombre == "ReqFlow Demo")
    )
    if organization is None:
        organization = Organizacion(
            nombre="ReqFlow Demo",
            descripcion="Organización local de desarrollo",
            autoriza_ia_externa=False,
            activo=True,
        )
        db.add(organization)
        db.flush()
    if demo and authorize_external_ai is not None:
        organization.autoriza_ia_externa = authorize_external_ai

    roles = {
        name: _get_or_create_role(db, name)
        for name in ("Solicitante", "Analista", "Administrador")
    }
    projects = [
        _get_or_create_project(db, organization, f"Proyecto {number}", f"Proyecto de demostración {number}")
        for number in (1, 2, 3)
    ]

    seed_users = [
        {
            "key": "analista_a",
            "email": "analista.a@ejemplo.test",
            "name": "Ana",
            "surname": "Analista",
            "active": True,
            "temporary": False,
            "projects": (projects[0], projects[1]),
        },
        {
            "key": "analista_b",
            "email": "analista.b@ejemplo.test",
            "name": "Bruno",
            "surname": "Analista",
            "active": True,
            "temporary": False,
            "projects": (projects[1], projects[2]),
        },
        {
            "key": "analista_inactivo",
            "email": "analista.inactivo@ejemplo.test",
            "name": "Carla",
            "surname": "Analista",
            "active": False,
            "temporary": False,
            "projects": (),
        },
        {
            "key": "analista_temporal",
            "email": "analista.temporal@ejemplo.test",
            "name": "Diana",
            "surname": "Analista",
            "active": True,
            "temporary": True,
            "projects": (),
        },
    ]
    if demo:
        seed_users.extend([
            {
                "key": "administrador",
                "email": "administrador@ejemplo.test",
                "name": "Eva",
                "surname": "Administradora",
                "active": True,
                "temporary": False,
                "role": "Administrador",
                "projects": (projects[0],),
            },
            {
                "key": "solicitante",
                "email": "solicitante@ejemplo.test",
                "name": "Fabián",
                "surname": "Solicitante",
                "active": True,
                "temporary": False,
                "role": "Solicitante",
                "projects": (projects[0],),
            },
        ])
    for seed_user in seed_users:
        user = _get_or_create_user(
            db,
            email=seed_user["email"],
            name=seed_user["name"],
            surname=seed_user["surname"],
            password=passwords[seed_user["key"]],
            active=seed_user["active"],
            temporary=seed_user["temporary"],
            now=seed_time,
        )
        _ensure_user_role(db, user, roles[seed_user.get("role", "Analista")], organization)
        for project in seed_user["projects"]:
            _ensure_project_assignment(db, user, project)
    db.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="Carga cuentas y proyectos ficticios de ReqFlow.")
    parser.add_argument("--demo", action="store_true", help="Incluye Administrador y Solicitante.")
    parser.add_argument(
        "--autorizar-ia-externa",
        action=argparse.BooleanOptionalAction,
        help="Cambia la autorización de IA externa de la organización ficticia.",
    )
    args = parser.parse_args()
    if args.autorizar_ia_externa is not None and not args.demo:
        parser.error("La autorización de IA externa requiere --demo.")

    passwords = required_seed_passwords(demo=args.demo)
    with SessionLocal.begin() as db:
        seed_data(db, passwords, demo=args.demo, authorize_external_ai=args.autorizar_ia_externa)
    print("Seed de demo completado." if args.demo else "Seed de desarrollo completado.")


if __name__ == "__main__":
    main()
