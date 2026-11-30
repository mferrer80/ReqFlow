import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.orm import Session

pytest.importorskip("app.auth", reason="Las pruebas de API de WF-03 requieren la integración con WF-01.")

from app.auth.crypto import hash_session_token, new_session_token
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.auth import Organizacion, Proyecto, Rol, Sesion, Usuario, UsuarioProyecto, UsuarioRol
from app.models.solicitudes import Estado, Historial, SolicitudInicial

ORIGEN = "http://localhost:5173"
RUTA = "/api/solicitudes"


@pytest.fixture
def postgres():
    url = os.getenv("REQFLOW_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Configurar REQFLOW_TEST_POSTGRES_URL para verificar la escritura en PostgreSQL.")
    esquema = f"wf03_{uuid4().hex}"
    admin = create_engine(url)
    engine = create_engine(url, connect_args={"options": f"-csearch_path={esquema}"})
    with admin.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {esquema}"))
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {esquema} CASCADE"))
        admin.dispose()


@pytest.fixture
def api(postgres):
    token = new_session_token()
    with Session(postgres) as db:
        organizacion = Organizacion(nombre="Organización de prueba")
        usuario = Usuario(
            nombre="Ana", apellido="Prueba", email="ana@ejemplo.test", password_hash="sin-login"
        )
        rol = Rol(nombre="Analista")
        db.add_all([organizacion, usuario, rol])
        db.flush()
        proyecto = Proyecto(nombre="Proyecto de prueba", id_organizacion=organizacion.id)
        db.add(proyecto)
        db.flush()
        db.add_all(
            [
                UsuarioRol(id_usuario=usuario.id, id_rol=rol.id, id_organizacion=organizacion.id),
                UsuarioProyecto(id_usuario=usuario.id, id_proyecto=proyecto.id),
                Sesion(id_usuario=usuario.id, token_hash=hash_session_token(token)),
                Estado(nombre="Ingresado", categoria="solicitud_inicial"),
            ]
        )
        datos = {
            "idProyecto": str(proyecto.id),
            "nombreReportante": "Ana Ejemplo",
            "funcionReportante": "Operadora",
            "msjOriginal": "Contraseña: DatoFicticio\nError al validar una factura.",
        }
        registrador = usuario.id
        db.commit()

    def get_test_db():
        with Session(postgres) as db:
            yield db

    app.dependency_overrides[get_db] = get_test_db
    headers = {
        "Origin": ORIGEN,
        "Cookie": f"{settings.session_cookie_name}={token}",
        "Idempotency-Key": str(uuid4()),
    }
    try:
        with TestClient(app) as client:
            yield client, datos, headers, registrador
    finally:
        app.dependency_overrides.pop(get_db, None)


def comprobar_totales(postgres, esperados):
    with Session(postgres) as db:
        assert db.scalar(select(func.count()).select_from(SolicitudInicial)) == esperados
        assert db.scalar(select(func.count()).select_from(Historial)) == esperados


def test_alta_y_reintentos(api, postgres, caplog):
    client, datos, headers, registrador = api
    creada = client.post(RUTA, json=datos, headers=headers)
    assert creada.status_code == 201
    recibo = creada.json()
    assert recibo["estado"] == "Ingresado"
    assert recibo["idProyecto"] == datos["idProyecto"]
    assert recibo["fechaRegistro"].endswith("Z")
    assert recibo["incluyeDatosEnmascarados"] is True
    assert "DatoFicticio" not in creada.text

    equivalente = {**datos, "msjOriginal": datos["msjOriginal"].replace("DatoFicticio", "OtroFicticio")}
    reintento = client.post(RUTA, json=equivalente, headers=headers)
    assert reintento.status_code == 200
    assert reintento.json() == recibo

    distinto = {**datos, "msjOriginal": "Otro pedido"}
    conflicto = client.post(RUTA, json=distinto, headers=headers)
    assert conflicto.status_code == 409
    assert conflicto.json()["codigo"] == "CLAVE_IDEMPOTENCIA_EN_CONFLICTO"

    comprobacion = client.post(RUTA, json=datos, headers={**headers, "Idempotency-Key": str(uuid4())})
    assert comprobacion.status_code == 201
    assert comprobacion.json()["id"] != recibo["id"]
    assert "DatoFicticio" not in caplog.text
    comprobar_totales(postgres, 2)
    with Session(postgres) as db:
        for solicitud, estado, historial in db.execute(
            select(SolicitudInicial, Estado, Historial)
            .join(Estado, Estado.id == SolicitudInicial.id_estado)
            .join(Historial, Historial.id_solicitud_inicial == SolicitudInicial.id)
        ):
            assert solicitud.id_usuario_registrado == historial.id_usuario == registrador
            assert solicitud.msj_original == "Contraseña: [DATO OCULTO]\nError al validar una factura."
            assert estado.nombre == "Ingresado"
            assert historial.fecha_accion == solicitud.fecha_registro
            assert historial.tipo_accion == "Ingreso"


@pytest.mark.parametrize(
    ("caso", "status", "codigo"),
    [
        ("sin_cookie", 401, "AUTENTICACION_REQUERIDA"),
        ("cookie_invalida", 401, "SESION_INVALIDA"),
        ("password_pendiente", 403, "CAMBIO_PASSWORD_REQUERIDO"),
        ("sin_rol", 403, "ROL_NO_PERMITIDO"),
        ("rol_en_otra_org", 404, "PROYECTO_NO_ENCONTRADO"),
        ("org_inactiva", 404, "PROYECTO_NO_ENCONTRADO"),
        ("proyecto_inactivo", 404, "PROYECTO_NO_ENCONTRADO"),
        ("proyecto_sin_asignacion", 404, "PROYECTO_NO_ENCONTRADO"),
        ("proyecto_inexistente", 404, "PROYECTO_NO_ENCONTRADO"),
        ("origen_invalido", 403, "ORIGEN_NO_PERMITIDO"),
    ],
)
def test_control_de_acceso(api, postgres, caso, status, codigo):
    client, datos, headers, registrador = api
    with Session(postgres) as db:
        proyecto = db.scalar(select(Proyecto))
        if caso == "sin_cookie":
            del headers["Cookie"]
        elif caso == "cookie_invalida":
            headers["Cookie"] = f"{settings.session_cookie_name}=invalida"
        elif caso == "password_pendiente":
            db.get(Usuario, registrador).debe_cambiar_password = True
        elif caso in {"sin_rol", "rol_en_otra_org", "org_inactiva"}:
            asignacion = db.scalar(select(UsuarioRol))
            if caso != "sin_rol":
                otra = Organizacion(nombre="Otra organización activa")
                db.add(otra)
                db.flush()
                db.add(UsuarioRol(id_usuario=registrador, id_rol=asignacion.id_rol, id_organizacion=otra.id))
            if caso == "org_inactiva":
                db.get(Organizacion, proyecto.id_organizacion).activo = False
            else:
                otro_rol = Rol(nombre="Administrador")
                db.add(otro_rol)
                db.flush()
                asignacion.id_rol = otro_rol.id
        elif caso == "proyecto_inactivo":
            proyecto.activo = False
        elif caso == "proyecto_sin_asignacion":
            db.delete(db.scalar(select(UsuarioProyecto)))
        elif caso == "proyecto_inexistente":
            datos["idProyecto"] = str(uuid4())
        elif caso == "origen_invalido":
            headers["Origin"] = "https://ajeno.example"
        db.commit()

    respuesta = client.post(RUTA, json=datos, headers=headers)
    assert respuesta.status_code == status
    assert respuesta.json()["codigo"] == codigo
    comprobar_totales(postgres, 0)


def test_valida_cuerpo_y_clave(api, postgres):
    client, datos, headers, _ = api
    cuerpos = [
        ({**datos, "nombreReportante": "  "}, headers),
        ({**datos, "idUsuarioRegistrado": str(uuid4())}, headers),
        (datos, {**headers, "Idempotency-Key": "invalida"}),
        (datos, {key: value for key, value in headers.items() if key != "Idempotency-Key"}),
    ]
    for cuerpo, encabezados in cuerpos:
        respuesta = client.post(RUTA, json=cuerpo, headers=encabezados)
        assert respuesta.status_code == 422
        assert respuesta.json()["codigo"] == "SOLICITUD_INVALIDA"
        assert "DatoFicticio" not in respuesta.text
    comprobar_totales(postgres, 0)


def test_preflight_acepta_idempotency_key(api):
    client, _, _, _ = api
    respuesta = client.options(
        RUTA,
        headers={
            "Origin": ORIGEN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,idempotency-key",
        },
    )
    assert respuesta.status_code == 200
    assert "idempotency-key" in respuesta.headers["Access-Control-Allow-Headers"].lower()
    assert respuesta.headers["Access-Control-Allow-Credentials"] == "true"


def test_concurrencia_con_conexiones_independientes(api, postgres):
    client, datos, headers, _ = api
    barrera = Barrier(2)

    def sincronizar_inserts(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO solicitud_inicial"):
            barrera.wait(timeout=10)

    event.listen(postgres, "before_cursor_execute", sincronizar_inserts)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            primera = executor.submit(client.post, RUTA, json=datos, headers=headers)
            segunda = executor.submit(client.post, RUTA, json=datos, headers=headers)
            respuestas = [primera.result(timeout=15), segunda.result(timeout=15)]
    finally:
        event.remove(postgres, "before_cursor_execute", sincronizar_inserts)

    assert sorted(r.status_code for r in respuestas) == [200, 201]
    assert respuestas[0].json() == respuestas[1].json()
    comprobar_totales(postgres, 1)


def test_error_al_guardar_historial_revierte_solicitud_y_permite_reintentar(api, postgres, caplog):
    client, datos, headers, _ = api
    with postgres.begin() as conn:
        conn.execute(text("ALTER TABLE historial ADD CONSTRAINT fallo_simulado CHECK (false)"))

    fallo = client.post(RUTA, json=datos, headers=headers)
    assert fallo.status_code == 500
    assert fallo.json()["codigo"] == "ERROR_INTERNO"
    assert "DatoFicticio" not in fallo.text + caplog.text
    comprobar_totales(postgres, 0)

    with postgres.begin() as conn:
        conn.execute(text("ALTER TABLE historial DROP CONSTRAINT fallo_simulado"))
    assert client.post(RUTA, json=datos, headers=headers).status_code == 201
    comprobar_totales(postgres, 1)
