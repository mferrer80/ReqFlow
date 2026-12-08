from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, func, select, text, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.auth.crypto import hash_session_token, new_session_token
from app.core.config import settings
from app.core.errors import APIError
from app.db.base import Base
from app.models.auth import Organizacion, Proyecto, Rol, Sesion, Usuario, UsuarioProyecto, UsuarioRol
from app.models.solicitudes import Estado, Historial, SolicitudInicial
from app.models.wf04 import Incidencia
from app.models.wf05 import Resolucion, TipoTrabajo
from app.services.wf05 import registrar_resolucion


ORIGEN = "http://localhost:5173"


@pytest.fixture
def wf05_api(client, db_session):
    organizacion = Organizacion(nombre="Organización WF05")
    usuario = Usuario(
        nombre="Ana",
        apellido="Prueba",
        email="ana-wf05@ejemplo.test",
        password_hash="sin-login",
    )
    rol = Rol(nombre="Analista")
    db_session.add_all([organizacion, usuario, rol])
    db_session.flush()

    proyecto = Proyecto(nombre="Proyecto WF05", id_organizacion=organizacion.id)
    db_session.add(proyecto)
    db_session.flush()
    db_session.add_all(
        [
            UsuarioRol(
                id_usuario=usuario.id,
                id_rol=rol.id,
                id_organizacion=organizacion.id,
            ),
            UsuarioProyecto(id_usuario=usuario.id, id_proyecto=proyecto.id),
        ]
    )

    estados = {}
    for nombre in ("Ingresado",):
        estado = Estado(
            nombre=nombre, categoria="solicitud_inicial", activo=True
        )
        db_session.add(estado)
        db_session.flush()
        estados[("solicitud_inicial", nombre)] = estado.id
    for nombre in ("Registrada", "En curso", "Resuelta"):
        estado = Estado(nombre=nombre, categoria="incidencia", activo=True)
        db_session.add(estado)
        db_session.flush()
        estados[("incidencia", nombre)] = estado.id

    tipo_trabajo = TipoTrabajo(nombre="fix", descripcion="Corrección de errores")
    db_session.add(tipo_trabajo)
    db_session.flush()

    solicitud = SolicitudInicial(
        numero=1,
        id_proyecto=proyecto.id,
        id_usuario_registrado=usuario.id,
        nombre_reportante="Ana Prueba",
        funcion_reportante="Analista",
        msj_original="La factura no valida.",
        id_estado=estados[("solicitud_inicial", "Ingresado")],
        clave_idempotencia=uuid4(),
        incluye_datos_enmascarados=False,
    )
    db_session.add(solicitud)
    db_session.flush()

    incidencia = Incidencia(
        id_solicitud_inicial=solicitud.id,
        titulo="No valida factura",
        tipo="Error",
        descripcion="La factura no se puede validar.",
        id_estado=estados[("incidencia", "Registrada")],
        id_responsable=usuario.id,
    )
    db_session.add(incidencia)
    db_session.flush()
    db_session.add(
        Historial(
            id_solicitud_inicial=solicitud.id,
            id_usuario=usuario.id,
            id_incidencia=incidencia.id,
            tipo_accion="Incidencia manual registrada",
            id_estado_nuevo=estados[("incidencia", "Registrada")],
        )
    )

    token = new_session_token()
    db_session.add(Sesion(id_usuario=usuario.id, token_hash=hash_session_token(token)))
    db_session.commit()
    headers = {
        "Origin": ORIGEN,
        "Cookie": f"{settings.session_cookie_name}={token}",
    }
    return (
        client,
        db_session,
        usuario,
        organizacion,
        proyecto,
        solicitud,
        incidencia,
        estados,
        tipo_trabajo,
        headers,
    )


def test_listado_detalle_filtros_y_acceso_por_proyecto(wf05_api):
    (
        client,
        db,
        usuario,
        organizacion,
        proyecto,
        solicitud,
        incidencia,
        estados,
        tipo_trabajo,
        headers,
    ) = wf05_api

    listado = client.get(
        f"/api/incidencias?proyectoId={proyecto.id}&estado=Registrada",
        headers=headers,
    )
    assert listado.status_code == 200
    assert len(listado.json()["incidencias"]) == 1
    assert listado.json()["incidencias"][0]["id"] == str(incidencia.id)
    assert listado.json()["incidencias"][0]["solicitud"]["numero"] == "SOL000001"

    detalle = client.get(f"/api/incidencias/{incidencia.id}", headers=headers)
    assert detalle.status_code == 200
    cuerpo = detalle.json()
    assert cuerpo["proyecto"] == {"id": str(proyecto.id), "nombre": proyecto.nombre}
    assert cuerpo["solicitud"]["id"] == str(solicitud.id)
    assert cuerpo["historial"][0]["estadoNuevo"] == "Registrada"
    assert cuerpo["historial"][0]["actor"]["id"] == str(usuario.id)

    proyecto_ajeno = Proyecto(nombre="Proyecto ajeno WF05", id_organizacion=organizacion.id)
    usuario_ajeno = Usuario(
        nombre="Bruno",
        apellido="Prueba",
        email="bruno-wf05@ejemplo.test",
        password_hash="sin-login",
    )
    db.add_all([proyecto_ajeno, usuario_ajeno])
    db.flush()
    rol = db.scalar(select(Rol).where(Rol.nombre == "Analista"))
    db.add_all(
        [
            UsuarioRol(
                id_usuario=usuario_ajeno.id,
                id_rol=rol.id,
                id_organizacion=organizacion.id,
            ),
            UsuarioProyecto(
                id_usuario=usuario_ajeno.id,
                id_proyecto=proyecto_ajeno.id,
            ),
        ]
    )
    token_ajeno = new_session_token()
    db.add(
        Sesion(
            id_usuario=usuario_ajeno.id,
            token_hash=hash_session_token(token_ajeno),
        )
    )
    db.commit()
    headers_ajeno = {
        "Origin": ORIGEN,
        "Cookie": f"{settings.session_cookie_name}={token_ajeno}",
    }

    listado_ajeno = client.get(
        f"/api/incidencias?proyectoId={proyecto.id}", headers=headers_ajeno
    )
    assert listado_ajeno.status_code == 200
    assert listado_ajeno.json() == {"incidencias": []}

    inaccesible = client.get(f"/api/incidencias/{incidencia.id}", headers=headers_ajeno)
    inexistente = client.get(f"/api/incidencias/{uuid4()}", headers=headers_ajeno)
    assert inaccesible.status_code == inexistente.status_code == 404
    assert inaccesible.json() == inexistente.json()


def test_catalogo_de_tipos_de_trabajo_solo_devuelve_activos(wf05_api):
    client, db, _, _, _, _, _, _, tipo_trabajo, headers = wf05_api
    db.add(TipoTrabajo(nombre="oculto", activo=False))
    db.commit()

    respuesta = client.get("/api/tipos-trabajo", headers=headers)
    assert respuesta.status_code == 200
    assert [item["id"] for item in respuesta.json()] == [str(tipo_trabajo.id)]


def test_cambio_a_en_curso_es_idempotente_y_registra_estados(wf05_api):
    client, db, _, _, _, _, incidencia, _, _, headers = wf05_api
    clave = str(uuid4())
    ruta = f"/api/incidencias/{incidencia.id}/estado"
    body = {"estado": "En curso"}
    cabeceras = {**headers, "Idempotency-Key": clave}

    primero = client.patch(ruta, json=body, headers=cabeceras)
    reintento = client.patch(ruta, json=body, headers=cabeceras)
    assert primero.status_code == reintento.status_code == 200
    assert primero.json() == reintento.json()
    assert primero.json()["estadoAnterior"] == "Registrada"
    assert primero.json()["estadoNuevo"] == "En curso"
    assert (
        db.scalar(
            select(func.count())
            .select_from(Historial)
            .where(Historial.tipo_accion == "Incidencia pasó a En curso")
        )
        == 1
    )

    nuevo_intento = client.patch(
        ruta,
        json=body,
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert nuevo_intento.status_code == 409
    assert nuevo_intento.json()["codigo"] == "TRANSICION_ESTADO_INVALIDA"


def test_resolucion_directa_y_reintento_no_duplican(wf05_api):
    client, db, _, _, _, _, incidencia, _, tipo, headers = wf05_api
    ruta = f"/api/incidencias/{incidencia.id}/resolver"
    body = {"solucionAplicada": "Se corrigió la validación.", "idTipoTrabajo": str(tipo.id)}
    clave = str(uuid4())
    cabeceras = {**headers, "Idempotency-Key": clave}

    primera = client.post(ruta, json=body, headers=cabeceras)
    reintento = client.post(ruta, json=body, headers=cabeceras)
    assert primera.status_code == 201
    assert reintento.status_code == 200
    assert primera.json() == reintento.json()

    detalle = client.get(f"/api/incidencias/{incidencia.id}", headers=headers)
    assert detalle.json()["estado"] == "Resuelta"
    assert detalle.json()["resolucion"]["solucionAplicada"] == body["solucionAplicada"]
    assert detalle.json()["historial"][-1]["estadoAnterior"] == "Registrada"
    assert detalle.json()["historial"][-1]["estadoNuevo"] == "Resuelta"
    assert db.scalar(select(func.count()).select_from(Resolucion)) == 1

    otra_clave = client.post(
        ruta,
        json=body,
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert otra_clave.status_code == 409


def test_resolucion_desde_en_curso_y_validaciones(wf05_api):
    client, db, _, _, _, _, incidencia, _, tipo, headers = wf05_api
    ruta_estado = f"/api/incidencias/{incidencia.id}/estado"
    cambio = client.patch(
        ruta_estado,
        json={"estado": "En curso"},
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert cambio.status_code == 200

    ruta = f"/api/incidencias/{incidencia.id}/resolver"
    sin_solucion = client.post(
        ruta,
        json={"idTipoTrabajo": str(tipo.id)},
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert sin_solucion.status_code == 422

    tipo_inexistente = client.post(
        ruta,
        json={
            "solucionAplicada": "Solución aplicada.",
            "idTipoTrabajo": str(uuid4()),
        },
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert tipo_inexistente.status_code == 422
    assert tipo_inexistente.json()["codigo"] == "TIPO_TRABAJO_INVALIDO"

    respuesta = client.post(
        ruta,
        json={
            "solucionAplicada": "Se corrigió la validación.",
            "idTipoTrabajo": str(tipo.id),
        },
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["tipoTrabajo"]["nombre"] == "fix"
    assert db.scalar(select(func.count()).select_from(Resolucion)) == 1


def test_error_al_guardar_historial_revierte_resolucion_y_estado(wf05_api):
    client, db, _, _, _, _, incidencia, _, tipo, headers = wf05_api
    ruta = f"/api/incidencias/{incidencia.id}/resolver"

    def fallar_historial(mapper, connection, target):
        if target.tipo_accion == "Incidencia resuelta":
            raise RuntimeError("Fallo de historial simulado")

    event.listen(Historial, "before_insert", fallar_historial)
    try:
        respuesta = client.post(
            ruta,
            json={
                "solucionAplicada": "Se corrigió la validación.",
                "idTipoTrabajo": str(tipo.id),
            },
            headers={**headers, "Idempotency-Key": str(uuid4())},
        )
    finally:
        event.remove(Historial, "before_insert", fallar_historial)

    db.expire_all()
    assert respuesta.status_code == 500
    assert db.get(Incidencia, incidencia.id).id_estado == estados_id(db, "Registrada")
    assert db.scalar(select(func.count()).select_from(Resolucion)) == 0
    assert (
        db.scalar(
            select(func.count())
            .select_from(Historial)
            .where(Historial.tipo_accion == "Incidencia resuelta")
        )
        == 0
    )


def estados_id(db, nombre: str) -> UUID:
    return db.scalar(
        select(Estado.id).where(
            Estado.categoria == "incidencia",
            Estado.nombre == nombre,
        )
    )


@pytest.fixture
def postgres_wf05():
    url = os.getenv("REQFLOW_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Configurar REQFLOW_TEST_POSTGRES_URL para probar concurrencia en PostgreSQL.")
    nombre_db = (make_url(url).database or "").lower()
    url_app = os.getenv("DATABASE_URL")
    if "test" not in nombre_db or (url_app and make_url(url).render_as_string(hide_password=True) == make_url(url_app).render_as_string(hide_password=True)):
        pytest.skip("La concurrencia requiere una base dedicada cuyo nombre contenga test.")
    schema = f"wf05_{uuid4().hex}"
    admin = create_engine(url)
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    with admin.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()


def test_envios_concurrentes_de_resolucion_con_misma_clave_crean_una_sola(
    postgres_wf05,
):
    engine = postgres_wf05
    organizacion = Organizacion(nombre="Organización concurrente WF05")
    usuario = Usuario(
        nombre="Ana",
        apellido="Prueba",
        email=f"ana-{uuid4()}@ejemplo.test",
        password_hash="sin-login",
    )
    rol = Rol(nombre="Analista")
    with Session(engine) as db:
        db.add_all([organizacion, usuario, rol])
        db.flush()
        proyecto = Proyecto(nombre="Proyecto concurrencia WF05", id_organizacion=organizacion.id)
        db.add(proyecto)
        db.flush()
        db.add_all(
            [
                UsuarioRol(
                    id_usuario=usuario.id,
                    id_rol=rol.id,
                    id_organizacion=organizacion.id,
                ),
                UsuarioProyecto(id_usuario=usuario.id, id_proyecto=proyecto.id),
            ]
        )
        estado_solicitud = Estado(
            nombre="Ingresado", categoria="solicitud_inicial", activo=True
        )
        estado_incidencia = Estado(
            nombre="Registrada", categoria="incidencia", activo=True
        )
        estado_resuelta = Estado(
            nombre="Resuelta", categoria="incidencia", activo=True
        )
        tipo = TipoTrabajo(nombre="fix")
        db.add_all([estado_solicitud, estado_incidencia, estado_resuelta, tipo])
        db.flush()
        solicitud = SolicitudInicial(
            numero=1,
            id_proyecto=proyecto.id,
            id_usuario_registrado=usuario.id,
            nombre_reportante="Ana",
            funcion_reportante="Analista",
            msj_original="Incidencia para concurrencia.",
            id_estado=estado_solicitud.id,
            clave_idempotencia=uuid4(),
            incluye_datos_enmascarados=False,
        )
        db.add(solicitud)
        db.flush()
        incidencia = Incidencia(
            id_solicitud_inicial=solicitud.id,
            titulo="Prueba concurrente",
            tipo="Error",
            descripcion="Descripción.",
            id_estado=estado_incidencia.id,
            id_responsable=usuario.id,
        )
        db.add(incidencia)
        db.commit()
        id_incidencia = incidencia.id
        id_usuario = usuario.id
        id_tipo = tipo.id

    clave = uuid4()
    barrera = Barrier(2)

    def resolver():
        with Session(engine) as db:
            barrera.wait(timeout=10)
            resolucion, creada = registrar_resolucion(
                db,
                id_incidencia,
                id_usuario,
                clave,
                "Se corrigió concurrentemente.",
                id_tipo,
            )
            return resolucion.id, creada

    with ThreadPoolExecutor(max_workers=2) as pool:
        resultados = list(pool.map(lambda _: resolver(), range(2)))

    assert resultados[0][0] == resultados[1][0]
    assert sum(creada for _, creada in resultados) == 1
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Resolucion)) == 1
        assert (
            db.scalar(
                select(func.count())
                .select_from(Historial)
                .where(Historial.tipo_accion == "Incidencia resuelta")
            )
            == 1
        )
