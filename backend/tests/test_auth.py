from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth.crypto import hash_password, hash_session_token, new_session_token
from app.auth.limiter import AddressRateLimiter
from app.core.clock import clock
from app.core.config import settings
from app.models.auth import (
    IntentoAcceso,
    Organizacion,
    Proyecto,
    Rol,
    Sesion,
    Usuario,
    UsuarioProyecto,
    UsuarioRol,
)

ALLOWED_ORIGIN = "http://localhost:5173"
COOKIE_NAME = "reqflow_session"


class FrozenClock:
    def __init__(self) -> None:
        self.current = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self.current

    def advance(self, delta: timedelta) -> None:
        self.current += delta


@pytest.fixture
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> FrozenClock:
    result = FrozenClock()
    monkeypatch.setattr(clock, "now", result.now)
    return result


def create_user(
    db: Session,
    *,
    email: str = "analista@ejemplo.test",
    password: str = "ClaveDePrueba-Larga-123",
    active: bool = True,
    temporary: bool = False,
    expires_at: datetime | None = None,
    used_at: datetime | None = None,
) -> tuple[Usuario, Organizacion, Proyecto]:
    organization = Organizacion(nombre=f"Org {email}", activo=True, autoriza_ia_externa=False)
    role = db.scalar(select(Rol).where(Rol.nombre == "Analista"))
    if role is None:
        role = Rol(nombre="Analista")
    user = Usuario(
        nombre="Ana",
        apellido="Prueba",
        email=email,
        password_hash=hash_password(password),
        activo=active,
        debe_cambiar_password=temporary,
        password_temporal_vence=expires_at,
        password_temporal_usada_en=used_at,
    )
    db.add_all([organization, role, user])
    db.flush()
    project = Proyecto(
        nombre="Proyecto autorizado",
        descripcion="Proyecto de prueba",
        activo=True,
        id_organizacion=organization.id,
    )
    db.add(project)
    db.flush()
    db.add(UsuarioRol(id_usuario=user.id, id_rol=role.id, id_organizacion=organization.id))
    db.add(UsuarioProyecto(id_usuario=user.id, id_proyecto=project.id))
    db.commit()
    return user, organization, project


def login(client, email: str, password: str):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"Origin": ALLOWED_ORIGIN},
    )


def test_login_sets_http_only_cookie_and_me_returns_user(client, db_session, frozen_clock):
    user, _, _ = create_user(db_session)

    response = login(client, user.email.upper(), "ClaveDePrueba-Larga-123")

    assert response.status_code == 200
    assert response.json() == {
        "usuario": {
            "id": str(user.id),
            "nombre": "Ana",
            "apellido": "Prueba",
            "email": user.email,
        },
        "roles": [{"rol": "Analista", "idOrganizacion": str(user_role_org_id(db_session, user.id))}],
        "debeCambiarPassword": False,
    }
    cookie = response.headers["set-cookie"]
    assert "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower()
    session = db_session.scalar(select(Sesion).where(Sesion.id_usuario == user.id))
    assert session is not None
    session_token = client.cookies[COOKIE_NAME]
    if session.token_hash != hash_session_token(session_token) or session.token_hash == session_token:
        pytest.fail("La base debe guardar solo el hash SHA-256 del token de sesión.")
    created = session.creada_en
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    assert created == frozen_clock.current
    assert client.get("/api/auth/me").json() == response.json()

    first_token = client.cookies[COOKIE_NAME]
    second_login = login(client, user.email, "ClaveDePrueba-Larga-123")
    assert second_login.status_code == 200
    if client.cookies[COOKIE_NAME] == first_token:
        pytest.fail("Cada login exitoso debe emitir un token nuevo.")
    assert len(db_session.scalars(select(Sesion).where(Sesion.id_usuario == user.id)).all()) == 2


def user_role_org_id(db: Session, user_id):
    return db.scalar(select(UsuarioRol.id_organizacion).where(UsuarioRol.id_usuario == user_id))


def test_invalid_login_cases_share_exact_response(client, db_session, frozen_clock):
    create_user(db_session, email="wrong@ejemplo.test")
    create_user(db_session, email="inactive@ejemplo.test", active=False)
    no_role, _, _ = create_user(db_session, email="no-role@ejemplo.test")
    db_session.execute(delete(UsuarioRol).where(UsuarioRol.id_usuario == no_role.id))
    db_session.commit()
    create_user(
        db_session,
        email="expired@ejemplo.test",
        temporary=True,
        expires_at=frozen_clock.current - timedelta(seconds=1),
    )
    create_user(
        db_session,
        email="used@ejemplo.test",
        temporary=True,
        expires_at=frozen_clock.current + timedelta(hours=1),
        used_at=frozen_clock.current - timedelta(seconds=1),
    )

    responses = [
        login(client, "missing@ejemplo.test", "clave-incorrecta"),
        login(client, "wrong@ejemplo.test", "clave-incorrecta"),
        login(client, "inactive@ejemplo.test", "ClaveDePrueba-Larga-123"),
        login(client, "no-role@ejemplo.test", "ClaveDePrueba-Larga-123"),
        login(client, "expired@ejemplo.test", "ClaveDePrueba-Larga-123"),
        login(client, "used@ejemplo.test", "ClaveDePrueba-Larga-123"),
    ]

    assert all(response.status_code == 401 for response in responses)
    assert all(response.json() == responses[0].json() for response in responses)
    assert responses[0].json() == {
        "codigo": "CREDENCIALES_INVALIDAS",
        "mensaje": "Usuario o contraseña incorrectos. Esperá antes de reintentar.",
    }


def test_backoff_sequence_and_cooldown_do_not_check_password(
    client, db_session, frozen_clock
):
    email = "fallos@ejemplo.test"
    expected_delays = [2, 4, 8, 16, 30, 30]

    for failure_number in range(1, 3):
        assert login(client, email, "wrong").status_code == 401
        attempt = db_session.get(IntentoAcceso, email)
        assert attempt.fallos_consecutivos == failure_number
        assert attempt.proximo_intento_permitido is None

    for expected in expected_delays:
        failed = login(client, email, "wrong")
        assert failed.status_code == 401
        attempt = db_session.get(IntentoAcceso, email)
        allowed_at = attempt.proximo_intento_permitido
        if allowed_at.tzinfo is None:
            allowed_at = allowed_at.replace(tzinfo=timezone.utc)
        assert allowed_at == frozen_clock.current + timedelta(seconds=expected)
        current_failures = attempt.fallos_consecutivos

        waiting = login(client, email, "correct-password-would-not-be-checked")
        assert waiting.status_code == 429
        assert waiting.headers["retry-after"] == str(expected)
        assert waiting.json()["codigo"] == "ESPERA_REQUERIDA"
        assert db_session.get(IntentoAcceso, email).fallos_consecutivos == current_failures
        frozen_clock.advance(timedelta(seconds=expected))


def test_failure_counter_resets_after_configured_quiet_window(
    client, db_session, frozen_clock
):
    email = "ventana@ejemplo.test"
    for _ in range(3):
        assert login(client, email, "wrong").status_code == 401

    attempt = db_session.get(IntentoAcceso, email)
    assert attempt.fallos_consecutivos == 3
    assert attempt.proximo_intento_permitido is not None

    frozen_clock.advance(timedelta(minutes=settings.login_failures_window_minutes + 1))
    assert login(client, email, "wrong").status_code == 401

    reset_attempt = db_session.get(IntentoAcceso, email)
    assert reset_attempt.fallos_consecutivos == 1
    assert reset_attempt.proximo_intento_permitido is None


def test_ip_limit_does_not_change_email_failure_counter(client, db_session):
    client.app.state.login_limiter = AddressRateLimiter(limit=2)
    for _ in range(2):
        assert login(client, "limit@ejemplo.test", "bad").status_code == 401

    response = login(client, "limit@ejemplo.test", "bad")

    assert response.status_code == 429
    assert response.headers.get("retry-after")
    assert response.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN
    assert "retry-after" in response.headers.get("access-control-expose-headers", "").lower()
    assert response.json()["codigo"] == "LIMITE_POR_DIRECCION"
    assert db_session.get(IntentoAcceso, "limit@ejemplo.test").fallos_consecutivos == 2


@pytest.mark.parametrize("expiration_kind", ["idle", "absolute"])
def test_session_expires_by_idle_and_absolute_limits(
    client, db_session, frozen_clock, expiration_kind
):
    user, _, _ = create_user(db_session, email=f"{expiration_kind}@ejemplo.test")
    assert login(client, user.email, "ClaveDePrueba-Larga-123").status_code == 200
    session = db_session.scalar(select(Sesion).where(Sesion.id_usuario == user.id))
    if expiration_kind == "idle":
        frozen_clock.advance(timedelta(minutes=30))
    else:
        session.creada_en = frozen_clock.current - timedelta(hours=8)
        session.ultima_actividad = frozen_clock.current
        db_session.commit()

    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["codigo"] == "SESION_VENCIDA"


def test_session_activity_is_written_at_most_once_per_minute(
    client, db_session, frozen_clock
):
    user, _, _ = create_user(db_session, email="actividad@ejemplo.test")
    assert login(client, user.email, "ClaveDePrueba-Larga-123").status_code == 200
    session = db_session.scalar(select(Sesion).where(Sesion.id_usuario == user.id))

    frozen_clock.advance(timedelta(seconds=30))
    assert client.get("/api/auth/me").status_code == 200
    db_session.refresh(session)
    activity = session.ultima_actividad
    if activity.tzinfo is None:
        activity = activity.replace(tzinfo=timezone.utc)
    assert activity == frozen_clock.current - timedelta(seconds=30)

    frozen_clock.advance(timedelta(seconds=31))
    assert client.get("/api/auth/me").status_code == 200
    db_session.refresh(session)
    activity = session.ultima_actividad
    if activity.tzinfo is None:
        activity = activity.replace(tzinfo=timezone.utc)
    assert activity == frozen_clock.current


def test_temporary_password_gate_and_change_rotates_session(client, db_session, frozen_clock):
    user, _, _ = create_user(
        db_session,
        email="temporal@ejemplo.test",
        password="Temporal-Cuenta-Actual-123",
        temporary=True,
        expires_at=frozen_clock.current + timedelta(hours=1),
    )
    assert login(client, user.email, "Temporal-Cuenta-Actual-123").status_code == 200
    reused_temporary = login(client, user.email, "Temporal-Cuenta-Actual-123")
    assert reused_temporary.status_code == 401
    assert reused_temporary.json() == {
        "codigo": "CREDENCIALES_INVALIDAS",
        "mensaje": "Usuario o contraseña incorrectos. Esperá antes de reintentar.",
    }
    used_at = user.password_temporal_usada_en
    if used_at.tzinfo is None:
        used_at = used_at.replace(tzinfo=timezone.utc)
    assert used_at == frozen_clock.current
    current_session = db_session.scalar(select(Sesion).where(Sesion.id_usuario == user.id))
    second_token = new_session_token()
    other_session = Sesion(
        id_usuario=user.id,
        token_hash=hash_session_token(second_token),
        creada_en=frozen_clock.current,
        ultima_actividad=frozen_clock.current,
    )
    db_session.add(other_session)
    db_session.commit()

    assert client.get("/api/proyectos").status_code == 403
    assert client.get("/api/auth/me").json()["debeCambiarPassword"] is True
    mismatch = client.post(
        "/api/auth/cambiar-password",
        json={
            "nuevaPassword": "UnaClaveNueva-Distinta-456",
            "confirmacion": "OtraClaveNueva-Distinta-789",
        },
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["codigo"] == "PASSWORD_NO_COINCIDE"
    same_as_current = client.post(
        "/api/auth/cambiar-password",
        json={
            "nuevaPassword": "Temporal-Cuenta-Actual-123",
            "confirmacion": "Temporal-Cuenta-Actual-123",
        },
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert same_as_current.status_code == 422
    assert same_as_current.json()["codigo"] == "PASSWORD_IGUAL_A_ACTUAL"
    short = client.post(
        "/api/auth/cambiar-password",
        json={"nuevaPassword": "corta", "confirmacion": "corta"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert short.status_code == 422
    assert short.json()["codigo"] == "PASSWORD_CORTA"

    changed = client.post(
        "/api/auth/cambiar-password",
        json={
            "nuevaPassword": "UnaClaveNueva-Distinta-456",
            "confirmacion": "UnaClaveNueva-Distinta-456",
        },
        headers={"Origin": ALLOWED_ORIGIN},
    )

    assert changed.status_code == 204
    assert client.cookies[COOKIE_NAME] != second_token
    db_session.refresh(user)
    db_session.refresh(current_session)
    db_session.refresh(other_session)
    assert user.debe_cambiar_password is False
    assert user.password_temporal_vence is None
    assert user.password_temporal_usada_en is None
    rotated_token = client.cookies[COOKIE_NAME]
    if current_session.token_hash != hash_session_token(rotated_token):
        pytest.fail("La cookie rotada debe corresponder al hash de la sesión vigente.")
    if rotated_token == second_token:
        pytest.fail("El cambio de contraseña debe emitir un token nuevo.")
    assert current_session.revocada_en is None
    revoked_at = other_session.revocada_en
    if revoked_at.tzinfo is None:
        revoked_at = revoked_at.replace(tzinfo=timezone.utc)
    assert revoked_at == frozen_clock.current
    assert client.get("/api/proyectos").status_code == 200
    stale_session = client.get(
        "/api/auth/me",
        headers={"Cookie": f"{COOKIE_NAME}={second_token}"},
    )
    assert stale_session.status_code == 401


def test_project_queries_hide_unassigned_project(client, db_session, frozen_clock):
    user, organization, assigned = create_user(db_session, email="projects@ejemplo.test")
    role = db_session.scalar(select(Rol).where(Rol.nombre == "Analista"))
    unassigned = Proyecto(
        nombre="Proyecto privado",
        descripcion="No asignado",
        activo=True,
        id_organizacion=organization.id,
    )
    db_session.add(unassigned)
    db_session.commit()
    assert login(client, user.email, "ClaveDePrueba-Larga-123").status_code == 200

    listed = client.get("/api/proyectos")
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [str(assigned.id)]
    hidden = client.get(f"/api/proyectos/{unassigned.id}")
    missing = client.get("/api/proyectos/00000000-0000-0000-0000-000000000001")
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json()


def test_project_query_requires_org_role_and_active_organization(
    client, db_session, frozen_clock
):
    user, organization, assigned = create_user(db_session, email="org-projects@ejemplo.test")
    other_organization = Organizacion(
        nombre="Otra organización",
        activo=True,
        autoriza_ia_externa=False,
    )
    db_session.add(other_organization)
    db_session.flush()
    outside_project = Proyecto(
        nombre="Asignado sin rol",
        descripcion="La asignación no debe suplir el rol organizacional",
        activo=True,
        id_organizacion=other_organization.id,
    )
    db_session.add(outside_project)
    db_session.flush()
    db_session.add(UsuarioProyecto(id_usuario=user.id, id_proyecto=outside_project.id))
    db_session.commit()

    assert login(client, user.email, "ClaveDePrueba-Larga-123").status_code == 200
    visible = client.get("/api/proyectos")
    assert visible.status_code == 200
    assert [project["id"] for project in visible.json()] == [str(assigned.id)]
    assert client.get(f"/api/proyectos/{outside_project.id}").status_code == 404

    admin_role = Rol(nombre="Administrador")
    db_session.add(admin_role)
    db_session.flush()
    db_session.add(
        UsuarioRol(
            id_usuario=user.id, id_rol=admin_role.id, id_organizacion=other_organization.id
        )
    )
    db_session.commit()

    visible = client.get("/api/proyectos")
    analyst_projects = client.get("/api/proyectos", params={"soloAnalista": "true"})
    assert visible.status_code == analyst_projects.status_code == 200
    assert {project["id"] for project in visible.json()} == {str(assigned.id), str(outside_project.id)}
    assert [project["id"] for project in analyst_projects.json()] == [str(assigned.id)]

    organization.activo = False
    db_session.commit()

    inactive_list = client.get("/api/proyectos", params={"soloAnalista": "true"})
    hidden_inactive_project = client.get(f"/api/proyectos/{assigned.id}")
    missing_project = client.get("/api/proyectos/00000000-0000-0000-0000-000000000001")
    assert inactive_list.status_code == 200
    assert inactive_list.json() == []
    assert hidden_inactive_project.status_code == missing_project.status_code == 404
    assert hidden_inactive_project.json() == missing_project.json()


def test_disallowed_origin_is_rejected(client):
    response = client.post(
        "/api/auth/logout",
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403
    assert response.json()["codigo"] == "ORIGEN_NO_PERMITIDO"


def test_password_change_is_forbidden_without_mandatory_change(client, db_session):
    user, _, _ = create_user(db_session, email="regular@ejemplo.test")
    assert login(client, user.email, "ClaveDePrueba-Larga-123").status_code == 200

    response = client.post(
        "/api/auth/cambiar-password",
        json={
            "nuevaPassword": "UnaClaveNueva-Distinta-456",
            "confirmacion": "UnaClaveNueva-Distinta-456",
        },
        headers={"Origin": ALLOWED_ORIGIN},
    )

    assert response.status_code == 403
    assert response.json()["codigo"] == "CAMBIO_NO_PERMITIDO"


def test_cors_allows_only_the_configured_frontend_origin(client):
    response = client.options(
        "/api/auth/login",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert response.headers["access-control-allow-credentials"] == "true"


def test_logout_without_session_is_idempotent(client):
    response = client.post("/api/auth/logout", headers={"Origin": ALLOWED_ORIGIN})
    assert response.status_code == 204


def test_logout_revokes_the_session_and_clears_the_cookie(client, db_session):
    user, _, _ = create_user(db_session, email="logout@ejemplo.test")
    assert login(client, user.email, "ClaveDePrueba-Larga-123").status_code == 200
    revoked_token = client.cookies[COOKIE_NAME]
    session = db_session.scalar(select(Sesion).where(Sesion.id_usuario == user.id))

    response = client.post("/api/auth/logout", headers={"Origin": ALLOWED_ORIGIN})

    assert response.status_code == 204
    assert "reqflow_session=" in response.headers["set-cookie"]
    assert "max-age=0" in response.headers["set-cookie"].lower()
    db_session.refresh(session)
    assert session.revocada_en is not None
    reused_cookie = client.get(
        "/api/auth/me",
        headers={"Cookie": f"{COOKIE_NAME}={revoked_token}"},
    )
    assert reused_cookie.status_code == 401
    assert client.post("/api/auth/logout", headers={"Origin": ALLOWED_ORIGIN}).status_code == 204


def test_seed_is_idempotent_and_project_3_is_not_assigned_to_a(db_session, frozen_clock):
    from app.scripts.seed import seed_data

    passwords = {
        "analista_a": "seed-a-test-password",
        "analista_b": "seed-b-test-password",
        "analista_inactivo": "seed-inactive-test-password",
        "analista_temporal": "seed-temporary-test-password",
    }
    seed_data(db_session, passwords, now=frozen_clock.current)
    db_session.commit()

    def snapshot_seed_tables():
        snapshot = []
        for model in (Organizacion, Rol, Usuario, Proyecto, UsuarioRol, UsuarioProyecto):
            records = []
            for row in db_session.execute(select(model.__table__)).all():
                key = tuple(
                    row._mapping[column.name]
                    for column in model.__table__.primary_key.columns
                )
                values = tuple(
                    row._mapping[column.name]
                    for column in model.__table__.columns
                )
                records.append((key, values))
            records.sort(key=lambda item: tuple(str(part) for part in item[0]))
            snapshot.append((model.__tablename__, tuple(records)))
        return tuple(snapshot)

    first_snapshot = snapshot_seed_tables()
    first_counts = {
        model.__tablename__: db_session.scalar(select(func.count()).select_from(model))
        for model in (Organizacion, Rol, Usuario, Proyecto, UsuarioRol, UsuarioProyecto)
    }

    seed_data(db_session, passwords, now=frozen_clock.current + timedelta(hours=1))
    db_session.commit()
    second_snapshot = snapshot_seed_tables()
    second_counts = {
        model.__tablename__: db_session.scalar(select(func.count()).select_from(model))
        for model in (Organizacion, Rol, Usuario, Proyecto, UsuarioRol, UsuarioProyecto)
    }

    assert first_counts == second_counts
    if first_snapshot != second_snapshot:
        pytest.fail("La segunda ejecución del seed modificó las filas existentes.")
    analyst_a = db_session.scalar(select(Usuario).where(Usuario.email == "analista.a@ejemplo.test"))
    analyst_b = db_session.scalar(select(Usuario).where(Usuario.email == "analista.b@ejemplo.test"))
    project_3 = db_session.scalar(select(Proyecto).where(Proyecto.nombre == "Proyecto 3"))
    assert db_session.get(UsuarioProyecto, (analyst_a.id, project_3.id)) is None
    assert db_session.get(UsuarioProyecto, (analyst_b.id, project_3.id)) is not None


def test_seeded_analyst_a_sees_only_projects_one_and_two(
    client, db_session, frozen_clock
):
    from app.scripts.seed import seed_data

    passwords = {
        "analista_a": "seed-a-test-password",
        "analista_b": "seed-b-test-password",
        "analista_inactivo": "seed-inactive-test-password",
        "analista_temporal": "seed-temporary-test-password",
    }
    seed_data(db_session, passwords, now=frozen_clock.current)
    db_session.commit()
    analyst_a = db_session.scalar(select(Usuario).where(Usuario.email == "analista.a@ejemplo.test"))
    project_3 = db_session.scalar(select(Proyecto).where(Proyecto.nombre == "Proyecto 3"))

    assert login(client, analyst_a.email, passwords["analista_a"]).status_code == 200
    listed = client.get("/api/proyectos")
    assert listed.status_code == 200
    assert {project["nombre"] for project in listed.json()} == {"Proyecto 1", "Proyecto 2"}

    hidden = client.get(f"/api/proyectos/{project_3.id}")
    missing = client.get("/api/proyectos/00000000-0000-0000-0000-000000000001")
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json()
