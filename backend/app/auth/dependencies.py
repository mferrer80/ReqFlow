from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import Depends, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth.crypto import hash_session_token
from app.core.clock import utc_now
from app.core.config import settings
from app.core.errors import APIError
from app.db.session import get_db
from app.models.auth import Organizacion, Rol, Sesion, Usuario, UsuarioRol


@dataclass
class AuthContext:
    user: Usuario
    session: Sesion
    roles: list[dict[str, str | UUID]]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def active_roles(db: Session, user_id: UUID) -> list[dict[str, str | UUID]]:
    rows = db.execute(
        select(Rol.nombre, UsuarioRol.id_organizacion)
        .join(UsuarioRol, UsuarioRol.id_rol == Rol.id)
        .join(Organizacion, Organizacion.id == UsuarioRol.id_organizacion)
        .where(UsuarioRol.id_usuario == user_id, Organizacion.activo.is_(True))
        .order_by(Organizacion.nombre, Rol.nombre)
    ).all()
    return [{"rol": role_name, "idOrganizacion": organization_id} for role_name, organization_id in rows]


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def get_authenticated_context(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthContext:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        _clear_cookie(response)
        raise APIError(401, "AUTENTICACION_REQUERIDA", "Iniciá sesión para continuar.")

    session_record = db.scalar(
        select(Sesion).where(Sesion.token_hash == hash_session_token(token))
    )
    if session_record is None or session_record.revocada_en is not None:
        _clear_cookie(response)
        raise APIError(401, "SESION_INVALIDA", "La sesión no es válida o venció.")

    user = db.get(Usuario, session_record.id_usuario)
    if user is None or not user.activo:
        session_record.revocada_en = utc_now()
        db.commit()
        _clear_cookie(response)
        raise APIError(401, "SESION_INVALIDA", "La sesión no es válida o venció.")

    now = utc_now()
    expired_idle = now - _as_utc(session_record.ultima_actividad) >= timedelta(
        minutes=settings.session_idle_minutes
    )
    expired_absolute = now - _as_utc(session_record.creada_en) >= timedelta(
        hours=settings.session_absolute_hours
    )
    if expired_idle or expired_absolute:
        session_record.revocada_en = now
        db.commit()
        _clear_cookie(response)
        raise APIError(401, "SESION_VENCIDA", "La sesión no es válida o venció.")

    # The conditional update keeps activity writes to at most one per minute,
    # including when two requests arrive concurrently.
    activity_cutoff = now - timedelta(minutes=1)
    touched = db.execute(
        update(Sesion)
        .where(
            Sesion.id == session_record.id,
            Sesion.revocada_en.is_(None),
            Sesion.ultima_actividad <= activity_cutoff,
        )
        .values(ultima_actividad=now)
        .execution_options(synchronize_session=False)
    )
    if touched.rowcount:
        session_record.ultima_actividad = now
        db.commit()

    return AuthContext(user=user, session=session_record, roles=active_roles(db, user.id))


def require_password_change_complete(
    context: AuthContext = Depends(get_authenticated_context),
) -> AuthContext:
    if context.user.debe_cambiar_password:
        raise APIError(
            403,
            "CAMBIO_PASSWORD_REQUERIDO",
            "Cambiá la contraseña temporal para continuar.",
        )
    return context
