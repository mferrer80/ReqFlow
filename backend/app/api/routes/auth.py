from __future__ import annotations

import math
from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.crypto import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    hash_session_token,
    new_session_token,
    verify_password,
)
from app.auth.dependencies import AuthContext, active_roles, get_authenticated_context
from app.core.clock import utc_now
from app.core.config import settings
from app.core.errors import APIError
from app.db.session import get_db
from app.models.auth import IntentoAcceso, Sesion, Usuario

router = APIRouter(prefix="/api/auth", tags=["auth"])

GENERIC_LOGIN_MESSAGE = "Usuario o contraseña incorrectos. Esperá antes de reintentar."


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nuevaPassword: str = Field(max_length=1024)
    confirmacion: str = Field(max_length=1024)


def _normalize_email(value: str) -> str:
    return value.strip().lower()


def _cooldown_error(seconds: int) -> APIError:
    return APIError(
        429,
        "ESPERA_REQUERIDA",
        GENERIC_LOGIN_MESSAGE,
        extra={"esperaSegundos": seconds},
        headers={"Retry-After": str(seconds)},
    )


def _record_failure(db: Session, email: str, now) -> None:
    attempt = db.scalar(
        select(IntentoAcceso)
        .where(IntentoAcceso.email_normalizado == email)
        .with_for_update()
    )
    if attempt is None:
        attempt = IntentoAcceso(email_normalizado=email, fallos_consecutivos=0)
        db.add(attempt)
        try:
            db.flush()
        except IntegrityError:
            # Another request may have inserted this normalized address first.
            db.rollback()
            attempt = db.scalar(
                select(IntentoAcceso)
                .where(IntentoAcceso.email_normalizado == email)
                .with_for_update()
            )
            if attempt is None:
                raise

    if attempt.ultimo_fallo is not None:
        last_failure = attempt.ultimo_fallo
        if last_failure.tzinfo is None:
            last_failure = last_failure.replace(tzinfo=now.tzinfo)
        if now - last_failure >= timedelta(minutes=settings.login_failures_window_minutes):
            attempt.fallos_consecutivos = 0

    attempt.fallos_consecutivos += 1
    attempt.ultimo_fallo = now
    if attempt.fallos_consecutivos >= 3:
        delay = min(30, 2 ** (attempt.fallos_consecutivos - 2))
        attempt.proximo_intento_permitido = now + timedelta(seconds=delay)
    else:
        attempt.proximo_intento_permitido = None
    db.commit()


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_absolute_hours * 60 * 60,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def _user_payload(context: AuthContext) -> dict:
    return {
        "usuario": {
            "id": context.user.id,
            "nombre": context.user.nombre,
            "apellido": context.user.apellido,
            "email": context.user.email,
        },
        "roles": context.roles,
        "debeCambiarPassword": context.user.debe_cambiar_password,
    }


@router.post("/login")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    now = utc_now()
    email = _normalize_email(body.email)
    attempt = db.scalar(
        select(IntentoAcceso).where(IntentoAcceso.email_normalizado == email)
    )
    if attempt and attempt.proximo_intento_permitido is not None:
        next_allowed = attempt.proximo_intento_permitido
        if next_allowed.tzinfo is None:
            next_allowed = next_allowed.replace(tzinfo=now.tzinfo)
        if next_allowed > now:
            seconds = max(1, math.ceil((next_allowed - now).total_seconds()))
            raise _cooldown_error(seconds)

    user = db.scalar(
        select(Usuario).where(Usuario.email == email).with_for_update()
    )
    password_hash = user.password_hash if user else DUMMY_PASSWORD_HASH
    password_matches = verify_password(password_hash, body.password)

    temporal_valid = True
    if user and user.debe_cambiar_password:
        expiry = user.password_temporal_vence
        if expiry is not None and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=now.tzinfo)
        temporal_valid = bool(
            expiry is not None
            and expiry > now
            and user.password_temporal_usada_en is None
        )

    roles = active_roles(db, user.id) if user else []
    valid = bool(
        user
        and password_matches
        and user.activo
        and roles
        and temporal_valid
    )
    if not valid:
        _record_failure(db, email, now)
        raise APIError(401, "CREDENCIALES_INVALIDAS", GENERIC_LOGIN_MESSAGE)

    assert user is not None
    token = new_session_token()
    session_record = Sesion(
        id_usuario=user.id,
        token_hash=hash_session_token(token),
        creada_en=now,
        ultima_actividad=now,
    )
    user.fecha_ult_acceso = now
    if user.debe_cambiar_password:
        # The database row is locked above, so two logins cannot consume the
        # same temporary password concurrently.
        user.password_temporal_usada_en = now
    if attempt:
        db.delete(attempt)
    db.add(session_record)
    db.commit()

    _set_session_cookie(response, token)
    return {
        "usuario": {
            "id": user.id,
            "nombre": user.nombre,
            "apellido": user.apellido,
            "email": user.email,
        },
        "roles": roles,
        "debeCambiarPassword": user.debe_cambiar_password,
    }


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        session_record = db.scalar(
            select(Sesion).where(Sesion.token_hash == hash_session_token(token))
        )
        if session_record and session_record.revocada_en is None:
            session_record.revocada_en = utc_now()
            db.commit()
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.status_code = 204
    return response


@router.get("/me")
def me(context: AuthContext = Depends(get_authenticated_context)) -> dict:
    return _user_payload(context)


@router.post("/cambiar-password", status_code=204)
def change_password(
    body: ChangePasswordRequest,
    response: Response,
    context: AuthContext = Depends(get_authenticated_context),
    db: Session = Depends(get_db),
) -> Response:
    if not context.user.debe_cambiar_password:
        raise APIError(403, "CAMBIO_NO_PERMITIDO", "No hay un cambio obligatorio pendiente.")
    if body.nuevaPassword != body.confirmacion:
        raise APIError(422, "PASSWORD_NO_COINCIDE", "Las contraseñas no coinciden.")
    if len(body.nuevaPassword) < settings.password_min_length:
        raise APIError(
            422,
            "PASSWORD_CORTA",
            f"La contraseña debe tener al menos {settings.password_min_length} caracteres.",
        )
    if verify_password(context.user.password_hash, body.nuevaPassword):
        raise APIError(422, "PASSWORD_IGUAL_A_ACTUAL", "La contraseña debe ser distinta de la actual.")

    user = db.scalar(
        select(Usuario).where(Usuario.id == context.user.id).with_for_update()
    )
    current_session = db.scalar(
        select(Sesion)
        .where(Sesion.id == context.session.id, Sesion.revocada_en.is_(None))
        .with_for_update()
    )
    if user is None or current_session is None:
        raise APIError(401, "SESION_INVALIDA", "La sesión no es válida o venció.")
    if not user.debe_cambiar_password:
        raise APIError(403, "CAMBIO_NO_PERMITIDO", "No hay un cambio obligatorio pendiente.")

    now = utc_now()
    new_token = new_session_token()
    user.password_hash = hash_password(body.nuevaPassword)
    user.debe_cambiar_password = False
    user.password_temporal_vence = None
    user.password_temporal_usada_en = None
    db.execute(
        update(Sesion)
        .where(
            Sesion.id_usuario == user.id,
            Sesion.id != current_session.id,
            Sesion.revocada_en.is_(None),
        )
        .values(revocada_en=now)
    )
    current_session.token_hash = hash_session_token(new_token)
    current_session.ultima_actividad = now
    db.commit()

    _set_session_cookie(response, new_token)
    response.status_code = 204
    return response
