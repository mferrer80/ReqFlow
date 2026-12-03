import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import event
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from app.auth.crypto import hash_session_token, new_session_token
from app.core.config import settings
from app.db.base import Base
from app.models.auth import Organizacion, Proyecto, Rol, Sesion, Usuario, UsuarioProyecto, UsuarioRol
from app.models.solicitudes import Estado, Historial, SolicitudInicial
from app.models.wf04 import Aclaracion, Incidencia, Propuesta
from app.services.wf04 import confirmar_propuesta

ORIGEN = "http://localhost:5173"


@pytest.fixture
def wf04_api(client, db_session):
    organizacion = Organizacion(nombre="Organización WF04")
    usuario = Usuario(
        nombre="Ana", apellido="Prueba", email="ana-wf04@ejemplo.test", password_hash="sin-login"
    )
    rol = Rol(nombre="Analista")
    db_session.add_all([organizacion, usuario, rol])
    db_session.flush()
    proyecto = Proyecto(nombre="Proyecto WF04", id_organizacion=organizacion.id)
    db_session.add(proyecto)
    db_session.flush()
    db_session.add_all([
        UsuarioRol(id_usuario=usuario.id, id_rol=rol.id, id_organizacion=organizacion.id),
        UsuarioProyecto(id_usuario=usuario.id, id_proyecto=proyecto.id),
    ])
    estados = {}
    for categoria, nombre in [
        ("solicitud_inicial", "Ingresado"),
        ("solicitud_inicial", "Análisis fallido"),
        ("solicitud_inicial", "En revisión"),
        ("solicitud_inicial", "Revisión finalizada"),
        ("propuesta", "Pendiente"),
        ("propuesta", "Confirmada"),
        ("propuesta", "Descartada"),
        ("incidencia", "Registrada"),
    ]:
        estado = Estado(nombre=nombre, categoria=categoria, activo=True)
        db_session.add(estado)
        db_session.flush()
        estados[(categoria, nombre)] = estado.id

    token = new_session_token()
    db_session.add(Sesion(id_usuario=usuario.id, token_hash=hash_session_token(token)))
    db_session.commit()
    cabeceras = {
        "Origin": ORIGEN,
        "Cookie": f"{settings.session_cookie_name}={token}",
    }
    return client, db_session, usuario, proyecto, estados, cabeceras


@pytest.fixture
def postgres_wf04():
    url = os.getenv("REQFLOW_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Configurar REQFLOW_TEST_POSTGRES_URL para probar concurrencia en PostgreSQL.")
    esquema = f"wf04_{uuid4().hex}"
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


def crear_solicitud(db, usuario, proyecto, estado_id, *, mensaje="Detalle original"):
    solicitud = SolicitudInicial(
        numero=1 + db.scalar(select(func.count()).select_from(SolicitudInicial)),
        id_proyecto=proyecto.id,
        id_usuario_registrado=usuario.id,
        nombre_reportante="Ana Prueba",
        funcion_reportante="Analista",
        msj_original=mensaje,
        id_estado=estado_id,
        clave_idempotencia=uuid4(),
        incluye_datos_enmascarados=False,
    )
    db.add(solicitud)
    db.commit()
    return solicitud


def crear_propuesta(db, solicitud, estados, *, titulo="Validación de factura"):
    propuesta = Propuesta(
        id_solicitud_inicial=solicitud.id,
        titulo=titulo,
        tipo="Error funcional",
        descripcion="La factura no se valida al guardarla.",
        preguntas_sugeridas=["¿Desde cuándo ocurre?"],
        id_estado=estados[("propuesta", "Pendiente")],
        version=1,
    )
    db.add(propuesta)
    db.commit()
    return propuesta


def nombre_estado(db, id_estado):
    return db.scalar(select(Estado.nombre).where(Estado.id == id_estado))


def test_lista_y_decision_respetan_registro_y_acceso_al_proyecto(wf04_api):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "En revisión")])
    propuesta = crear_propuesta(db, solicitud, estados)

    respuesta = client.get(f"/api/solicitudes/{solicitud.id}/propuestas", headers=cabeceras)
    assert respuesta.status_code == 200
    assert respuesta.json()["propuestas"][0]["id"] == str(propuesta.id)
    assert respuesta.json()["propuestas"][0]["version"] == 1

    otro_usuario = Usuario(
        nombre="Bruno", apellido="Prueba", email="bruno-wf04@ejemplo.test", password_hash="sin-login"
    )
    db.add(otro_usuario)
    db.flush()
    rol = db.scalar(select(Rol).where(Rol.nombre == "Analista"))
    organizacion = db.scalar(select(Organizacion))
    db.add_all([
        UsuarioRol(id_usuario=otro_usuario.id, id_rol=rol.id, id_organizacion=organizacion.id),
        UsuarioProyecto(id_usuario=otro_usuario.id, id_proyecto=proyecto.id),
    ])
    token_otro = new_session_token()
    db.add(Sesion(id_usuario=otro_usuario.id, token_hash=hash_session_token(token_otro)))
    db.commit()
    cabeceras_otro = {
        "Origin": ORIGEN,
        "Cookie": f"{settings.session_cookie_name}={token_otro}",
    }

    no_autorizada = client.get(
        f"/api/solicitudes/{solicitud.id}/propuestas", headers=cabeceras_otro
    )
    inexistente = client.get(
        f"/api/solicitudes/{uuid4()}/propuestas", headers=cabeceras
    )
    assert no_autorizada.status_code == inexistente.status_code == 404
    assert no_autorizada.json() == inexistente.json()
    decidir_ajena = client.post(
        f"/api/propuestas/{propuesta.id}/descartar",
        json={"version": 1},
        headers={**cabeceras_otro, "Idempotency-Key": str(uuid4())},
    )
    assert decidir_ajena.status_code == 404
    assert nombre_estado(db, db.get(Propuesta, propuesta.id).id_estado) == "Pendiente"


def test_edicion_versionada_confirmacion_individual_idempotencia_y_estado(wf04_api):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "En revisión")])
    primera = crear_propuesta(db, solicitud, estados, titulo="Primera")
    segunda = crear_propuesta(db, solicitud, estados, titulo="Segunda")

    editar = client.patch(
        f"/api/propuestas/{primera.id}",
        json={"version": 1, "titulo": "Primera corregida"},
        headers=cabeceras,
    )
    assert editar.status_code == 200
    assert editar.json()["version"] == 2
    assert editar.json()["titulo"] == "Primera corregida"

    stale = client.patch(
        f"/api/propuestas/{primera.id}",
        json={"version": 1, "titulo": "Edición vieja"},
        headers=cabeceras,
    )
    assert stale.status_code == 409
    assert stale.json()["codigo"] == "CONFLICTO_EDICION"

    clave = str(uuid4())
    confirmar = client.post(
        f"/api/propuestas/{primera.id}/confirmar",
        json={"version": 2},
        headers={**cabeceras, "Idempotency-Key": clave},
    )
    assert confirmar.status_code == 201
    incidencia_id = confirmar.json()["id"]
    assert confirmar.json()["idPropuesta"] == str(primera.id)
    assert confirmar.json()["estado"] == "Registrada"
    assert confirmar.json()["titulo"] == "Primera corregida"
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "En revisión"
    assert nombre_estado(db, db.get(Propuesta, segunda.id).id_estado) == "Pendiente"

    reintento = client.post(
        f"/api/propuestas/{primera.id}/confirmar",
        json={"version": 2},
        headers={**cabeceras, "Idempotency-Key": clave},
    )
    assert reintento.status_code == 200
    assert reintento.json()["id"] == incidencia_id
    assert db.scalar(select(func.count()).select_from(Incidencia)) == 1

    final = client.post(
        f"/api/propuestas/{segunda.id}/confirmar",
        json={"version": 1},
        headers={**cabeceras, "Idempotency-Key": str(uuid4())},
    )
    assert final.status_code == 201
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Revisión finalizada"
    assert db.scalar(select(func.count()).select_from(Incidencia)) == 2

    eventos = db.scalars(
        select(Historial).where(Historial.tipo_accion == "Propuesta confirmada")
    ).all()
    assert {evento.id_propuesta for evento in eventos} == {primera.id, segunda.id}
    assert all(evento.id_incidencia is not None for evento in eventos)


def test_descartar_no_crea_incidencia_y_termina_revision(wf04_api):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "En revisión")])
    propuesta = crear_propuesta(db, solicitud, estados)
    headers = {**cabeceras, "Idempotency-Key": str(uuid4())}

    descartada = client.post(
        f"/api/propuestas/{propuesta.id}/descartar",
        json={"version": 1},
        headers=headers,
    )
    assert descartada.status_code == 204
    assert nombre_estado(db, db.get(Propuesta, propuesta.id).id_estado) == "Descartada"
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Revisión finalizada"
    assert db.scalar(select(func.count()).select_from(Incidencia)) == 0

    repetir = client.post(
        f"/api/propuestas/{propuesta.id}/descartar",
        json={"version": 1},
        headers=headers,
    )
    assert repetir.status_code == 204
    editar_decidida = client.patch(
        f"/api/propuestas/{propuesta.id}",
        json={"version": 2, "titulo": "No editable"},
        headers=cabeceras,
    )
    assert editar_decidida.status_code == 409
    assert editar_decidida.json()["codigo"] == "PROPUESTA_YA_DECIDIDA"
    confirmar = client.post(
        f"/api/propuestas/{propuesta.id}/confirmar",
        json={"version": 1},
        headers={**cabeceras, "Idempotency-Key": str(uuid4())},
    )
    assert confirmar.status_code == 409
    assert confirmar.json()["codigo"] == "PROPUESTA_YA_DECIDIDA"


def test_registro_manual_es_idempotente_y_no_fabrica_propuesta(wf04_api):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")])
    alta = {
        "titulo": "Carga manual",
        "tipo": "Mejora",
        "descripcion": "Permitir guardar una plantilla.",
        "prioridad": "Media",
    }
    headers = {**cabeceras, "Idempotency-Key": str(uuid4())}

    creada = client.post(
        f"/api/solicitudes/{solicitud.id}/incidencias", json=alta, headers=headers
    )
    assert creada.status_code == 201
    assert creada.json()["idPropuesta"] is None
    assert creada.json()["idResponsable"] == str(usuario.id)
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Revisión finalizada"
    assert db.scalar(select(func.count()).select_from(Propuesta)) == 0

    repetida = client.post(
        f"/api/solicitudes/{solicitud.id}/incidencias", json=alta, headers=headers
    )
    assert repetida.status_code == 200
    assert repetida.json()["id"] == creada.json()["id"]
    distinta = client.post(
        f"/api/solicitudes/{solicitud.id}/incidencias",
        json={**alta, "titulo": "Otro título"},
        headers=headers,
    )
    assert distinta.status_code == 409
    assert distinta.json()["codigo"] == "CLAVE_IDEMPOTENCIA_EN_CONFLICTO"


def test_continuidad_manual_rechaza_propuesta_pendiente(wf04_api):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "En revisión")])
    crear_propuesta(db, solicitud, estados)
    respuesta = client.post(
        f"/api/solicitudes/{solicitud.id}/incidencias",
        json={"titulo": "Manual", "tipo": "Error", "descripcion": "Detalle"},
        headers={**cabeceras, "Idempotency-Key": str(uuid4())},
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "PROPUESTAS_PENDIENTES"
    assert db.scalar(select(func.count()).select_from(Incidencia)) == 0


def test_aclaraciones_conservan_actor_y_fecha_sin_cambiar_estado(wf04_api):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "Análisis fallido")])

    respuesta = client.post(
        f"/api/solicitudes/{solicitud.id}/aclaraciones",
        json={"texto": "El problema ocurre solo al cerrar el mes."},
        headers=cabeceras,
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["idUsuario"] == str(usuario.id)
    assert respuesta.json()["fechaRegistro"]
    estado_antes = db.get(SolicitudInicial, solicitud.id).id_estado

    lectura = client.get(f"/api/solicitudes/{solicitud.id}/aclaraciones", headers=cabeceras)
    assert lectura.status_code == 200
    assert len(lectura.json()) == 1
    assert lectura.json()[0]["texto"] == "El problema ocurre solo al cerrar el mes."
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Análisis fallido"
    assert db.get(SolicitudInicial, solicitud.id).id_estado == estado_antes
    assert db.scalar(select(func.count()).select_from(Propuesta)) == 0
    assert db.scalar(
        select(func.count()).select_from(Historial).where(Historial.tipo_accion == "Aclaración agregada")
    ) == 1
    assert db.scalar(select(func.count()).select_from(Aclaracion)) == 1


def test_falla_al_escribir_historial_revierte_confirmacion(wf04_api):
    _, db, usuario, proyecto, estados, _ = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "En revisión")])
    propuesta = crear_propuesta(db, solicitud, estados)

    def fallar_historial(mapper, connection, historial):
        if historial.tipo_accion == "Propuesta confirmada":
            raise RuntimeError("Fallo de persistencia simulado")

    event.listen(Historial, "before_insert", fallar_historial)
    try:
        with pytest.raises(RuntimeError, match="Fallo de persistencia simulado"):
            confirmar_propuesta(db, propuesta.id, usuario.id, 1, uuid4())
    finally:
        event.remove(Historial, "before_insert", fallar_historial)

    db.expire_all()
    assert nombre_estado(db, db.get(Propuesta, propuesta.id).id_estado) == "Pendiente"
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "En revisión"
    assert db.scalar(select(func.count()).select_from(Incidencia)) == 0


def test_confirmaciones_concurrentes_crean_una_sola_incidencia(postgres_wf04):
    engine = postgres_wf04
    organizacion = Organizacion(nombre="Organización concurrencia WF04")
    usuario = Usuario(
        nombre="Ana", apellido="Prueba", email="ana-concurrencia@ejemplo.test", password_hash="sin-login"
    )
    with Session(engine) as db:
        db.add_all([organizacion, usuario])
        db.flush()
        proyecto = Proyecto(nombre="Proyecto concurrencia WF04", id_organizacion=organizacion.id)
        db.add(proyecto)
        estados = {}
        for categoria, nombre in [
            ("solicitud_inicial", "En revisión"),
            ("solicitud_inicial", "Revisión finalizada"),
            ("propuesta", "Pendiente"),
            ("propuesta", "Confirmada"),
            ("incidencia", "Registrada"),
        ]:
            estado = Estado(nombre=nombre, categoria=categoria, activo=True)
            db.add(estado)
            db.flush()
            estados[(categoria, nombre)] = estado.id
        db.flush()
        solicitud = SolicitudInicial(
            numero=1,
            id_proyecto=proyecto.id,
            id_usuario_registrado=usuario.id,
            nombre_reportante="Ana Prueba",
            funcion_reportante="Analista",
            msj_original="Solicitud de prueba concurrente",
            id_estado=estados[("solicitud_inicial", "En revisión")],
            clave_idempotencia=uuid4(),
            incluye_datos_enmascarados=False,
        )
        db.add(solicitud)
        db.flush()
        propuesta = Propuesta(
            id_solicitud_inicial=solicitud.id,
            titulo="Validar factura",
            tipo="Error funcional",
            descripcion="No se puede validar la factura.",
            id_estado=estados[("propuesta", "Pendiente")],
            version=1,
        )
        db.add(propuesta)
        db.commit()
        id_usuario = usuario.id
        id_propuesta = propuesta.id

    barrera = Barrier(2)

    def confirmar():
        with Session(engine) as db:
            barrera.wait(timeout=10)
            incidencia, creada = confirmar_propuesta(
                db, id_propuesta, id_usuario, 1, uuid4()
            )
            return incidencia.id, creada

    with ThreadPoolExecutor(max_workers=2) as pool:
        resultados = list(pool.map(lambda _: confirmar(), range(2)))

    assert resultados[0][0] == resultados[1][0]
    assert sum(creada for _, creada in resultados) == 1
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Incidencia)) == 1
        assert db.scalar(
            select(func.count()).select_from(Historial).where(
                Historial.tipo_accion == "Propuesta confirmada"
            )
        ) == 1
        propuesta = db.get(Propuesta, id_propuesta)
        solicitud = db.scalar(select(SolicitudInicial).where(SolicitudInicial.id == propuesta.id_solicitud_inicial))
        assert nombre_estado(db, propuesta.id_estado) == "Confirmada"
        assert nombre_estado(db, solicitud.id_estado) == "Revisión finalizada"
