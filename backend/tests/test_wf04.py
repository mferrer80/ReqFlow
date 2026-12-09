import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier, Event
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import event
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.crypto import hash_session_token, new_session_token
from app.core.clock import utc_now
from app.core.config import settings
from app.core.errors import APIError
from app.db.base import Base
from app.models.auth import Organizacion, Proyecto, Rol, Sesion, Usuario, UsuarioProyecto, UsuarioRol
from app.models.solicitudes import Estado, Historial, SolicitudInicial
from app.models.wf04 import Aclaracion, Incidencia, Propuesta
from app.schemas.wf04 import IncidenciaManual
from app.services import groq, wf04
from app.services.wf04 import (
    ANALISIS_EN_CURSO,
    DURACION_RESERVA_ANALISIS,
    analizar_solicitud,
    confirmar_propuesta,
    registrar_incidencia_manual,
)

ORIGEN = "http://localhost:5173"


@pytest.fixture
def wf04_api(client, db_session):
    organizacion = Organizacion(
        nombre="Organización WF04", autoriza_ia_externa=True
    )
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
        ("solicitud_inicial", "En análisis"),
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


@pytest.fixture
def simular_groq(monkeypatch):
    monkeypatch.setattr(
        groq, "settings", replace(groq.settings, groq_enabled=True, groq_api_key="clave-ficticia")
    )
    generar = groq.generar_propuestas

    def configurar(responder):
        transporte = httpx.MockTransport(responder)
        monkeypatch.setattr(
            groq, "generar_propuestas", lambda texto: generar(texto, transporte=transporte)
        )

    return configurar


PROPUESTA_IA = {
    "titulo": "Error al validar el pedido",
    "tipo": "Error",
    "descripcion": "La validación del pedido falla.",
    "preguntasSugeridas": [],
}
ALTA_MANUAL = {
    "titulo": "Revisar validación",
    "tipo": "Informe de error",
    "descripcion": "La validación del pedido falla.",
}


def respuesta_ia(propuestas):
    return httpx.Response(
        200,
        json={
            "choices": [{
                "finish_reason": "stop",
                "message": {"content": json.dumps({"propuestas": propuestas})},
            }],
        },
    )


def test_analisis_persiste_lote_protegido_y_reutiliza_propuestas(wf04_api, simular_groq):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(
        db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")],
        mensaje="Quiero un filtro por fecha. Falló la validación. contraseña: ficticia-123",
    )
    segunda = {
        **PROPUESTA_IA, "tipo": "Mejora", "titulo": "Filtro por fecha",
        "preguntasSugeridas": ["¿Qué fecha se necesita filtrar?"],
    }
    enviados = []

    def responder(pedido):
        enviados.append(json.loads(pedido.content)["messages"][1]["content"])
        return respuesta_ia([PROPUESTA_IA, segunda])

    simular_groq(responder)
    ruta = f"/api/solicitudes/{solicitud.id}/analizar"
    clave = str(uuid4())
    creada = client.post(ruta, headers={**cabeceras, "Idempotency-Key": clave})
    assert creada.status_code == 201, creada.json()
    assert enviados == ["Quiero un filtro por fecha. Falló la validación. contraseña: [DATO OCULTO]"]
    propuestas = creada.json()["propuestas"]
    assert {propuesta["titulo"] for propuesta in propuestas} == {
        PROPUESTA_IA["titulo"], segunda["titulo"],
    }
    assert all(p["estado"] == "Pendiente" and p["version"] == 1 for p in propuestas)
    assert db.scalar(select(func.count()).select_from(Incidencia)) == 0
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "En revisión"
    assert client.get(ruta.removesuffix("analizar") + "propuestas", headers=cabeceras).json() == creada.json()

    editada = client.patch(
        f"/api/propuestas/{propuestas[0]['id']}",
        json={"titulo": "Título revisado", "version": 1},
        headers=cabeceras,
    )
    assert editada.status_code == 200
    repetida = client.post(ruta, headers={**cabeceras, "Idempotency-Key": clave})
    assert repetida.status_code == 200
    assert repetida.json()["propuestas"][0]["titulo"] == "Título revisado"
    assert client.post(ruta, headers={**cabeceras, "Idempotency-Key": str(uuid4())}).status_code == 409
    otra = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")])
    colision = client.post(
        f"/api/solicitudes/{otra.id}/analizar", headers={**cabeceras, "Idempotency-Key": clave}
    )
    assert colision.json()["codigo"] == "CLAVE_IDEMPOTENCIA_EN_CONFLICTO"
    assert len(enviados) == 1
    assert db.scalar(select(func.count()).select_from(Propuesta)) == 2


def test_resultado_vacio_es_exitoso_y_habilita_registro_manual(wf04_api, simular_groq):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(
        db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")], mensaje="Gracias."
    )
    simular_groq(lambda _: respuesta_ia([]))
    base = f"/api/solicitudes/{solicitud.id}"
    cabeceras_analisis = {**cabeceras, "Idempotency-Key": str(uuid4())}
    primera = client.post(f"{base}/analizar", headers=cabeceras_analisis)
    segunda = client.post(f"{base}/analizar", headers=cabeceras_analisis)
    assert primera.status_code == segunda.status_code == 200
    assert primera.json() == segunda.json() == {"propuestas": []}
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "En revisión"
    assert client.post(
        f"{base}/analizar", headers={**cabeceras, "Idempotency-Key": str(uuid4())}
    ).json()["codigo"] == "ANALISIS_YA_REALIZADO"
    assert db.scalar(select(func.count()).select_from(Incidencia)) == 0
    manual = client.post(
        f"{base}/incidencias", headers={**cabeceras, "Idempotency-Key": str(uuid4())},
        json=ALTA_MANUAL,
    )
    assert manual.status_code == 201
    assert manual.json()["idPropuesta"] is None


@pytest.mark.parametrize(
    ("habilitado", "clave", "codigo", "estado"),
    [(False, "clave-ficticia", "IA_DESHABILITADA", 403), (True, None, "IA_NO_CONFIGURADA", 503)],
)
def test_configuracion_faltante_conserva_solicitud_y_circuito_manual(
    wf04_api, monkeypatch, habilitado, clave, codigo, estado
):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")])
    monkeypatch.setattr(
        groq, "settings", replace(groq.settings, groq_enabled=habilitado, groq_api_key=clave)
    )
    base = f"/api/solicitudes/{solicitud.id}"
    cabeceras = {**cabeceras, "Idempotency-Key": str(uuid4())}
    respuesta = client.post(f"{base}/analizar", headers=cabeceras)
    assert (respuesta.status_code, respuesta.json()["codigo"]) == (estado, codigo)
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Ingresado"
    assert db.scalar(select(func.count()).select_from(Historial)) == 0
    assert client.post(f"{base}/incidencias", headers=cabeceras, json=ALTA_MANUAL).status_code == 201


@pytest.mark.parametrize(
    ("falla", "estado", "codigo"),
    [
        (httpx.Response(503), 503, "IA_NO_DISPONIBLE"),
        (httpx.Response(429, headers={"Retry-After": "8"}), 429, "IA_LIMITE_TEMPORAL"),
        (
            httpx.Response(400, json={"error": {"code": "blocked_api_access"}}),
            503, "IA_PRESUPUESTO_AGOTADO",
        ),
        (respuesta_ia([PROPUESTA_IA, {**PROPUESTA_IA, "idEstado": "Confirmada"}]), 502, "IA_RESPUESTA_INVALIDA"),
    ],
)
def test_fallo_de_analisis_rechaza_lote_completo_y_permite_alta_manual(
    wf04_api, simular_groq, falla, estado, codigo
):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")])
    base = f"/api/solicitudes/{solicitud.id}"
    simular_groq(lambda _: falla)
    respuesta = client.post(
        f"{base}/analizar", headers={**cabeceras, "Idempotency-Key": str(uuid4())}
    )
    assert (respuesta.status_code, respuesta.json()["codigo"]) == (estado, codigo)
    if estado == 429:
        assert respuesta.headers["Retry-After"] == "8"
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Análisis fallido"
    assert db.scalar(select(func.count()).select_from(Propuesta)) == 0
    assert db.scalar(select(func.count()).select_from(Incidencia)) == 0
    manual = client.post(
        f"{base}/incidencias", headers={**cabeceras, "Idempotency-Key": str(uuid4())},
        json=ALTA_MANUAL,
    )
    assert manual.status_code == 201
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Revisión finalizada"


@pytest.mark.parametrize("resultado_reintento", ["exitoso", "fallido", "rechazo_definitivo"])
def test_reintento_explicito_acotado(wf04_api, simular_groq, resultado_reintento):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")])
    ruta = f"/api/solicitudes/{solicitud.id}/analizar"
    solicitudes_groq = []

    def responder(_):
        solicitudes_groq.append(1)
        if resultado_reintento == "rechazo_definitivo":
            return httpx.Response(400)
        if len(solicitudes_groq) == 2 and resultado_reintento == "exitoso":
            return respuesta_ia([PROPUESTA_IA])
        return httpx.Response(503)

    simular_groq(responder)
    primera_clave = {**cabeceras, "Idempotency-Key": str(uuid4())}
    primera = client.post(ruta, headers=primera_clave)
    assert primera.status_code in {502, 503}
    assert client.post(ruta, headers=primera_clave).json()["codigo"] == "INTENTO_ANALISIS_FINALIZADO"
    reintento = client.post(ruta, headers={**cabeceras, "Idempotency-Key": str(uuid4())})
    if resultado_reintento == "rechazo_definitivo":
        assert reintento.json()["codigo"] == "ANALISIS_SIN_REINTENTOS"
        assert len(solicitudes_groq) == 1
    else:
        assert reintento.status_code == (201 if resultado_reintento == "exitoso" else 503)
        assert len(solicitudes_groq) == 2
    assert client.post(ruta, headers={**cabeceras, "Idempotency-Key": str(uuid4())}).status_code == 409
    assert db.scalar(select(func.count()).select_from(Incidencia)) == 0


def test_falla_de_persistencia_revierte_lote_y_habilita_manual(wf04_api, simular_groq):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")])
    base = f"/api/solicitudes/{solicitud.id}"
    simular_groq(lambda _: respuesta_ia([PROPUESTA_IA]))

    def rechazar_lote(*_):
        raise SQLAlchemyError("Fallo simulado")

    event.listen(Propuesta, "after_insert", rechazar_lote)
    try:
        respuesta = client.post(
            f"{base}/analizar", headers={**cabeceras, "Idempotency-Key": str(uuid4())}
        )
    finally:
        event.remove(Propuesta, "after_insert", rechazar_lote)
    assert respuesta.status_code == 500
    assert db.scalar(select(func.count()).select_from(Propuesta)) == 0
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Análisis fallido"
    assert client.post(
        f"{base}/incidencias", headers={**cabeceras, "Idempotency-Key": str(uuid4())},
        json=ALTA_MANUAL,
    ).status_code == 201


def test_vencimiento_descarta_respuesta_tardia_y_preserva_continuidad(
    wf04_api, simular_groq, monkeypatch
):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")])
    inicio = utc_now()
    monkeypatch.setattr(wf04, "utc_now", lambda: inicio)

    def responder(_):
        monkeypatch.setattr(wf04, "utc_now", lambda: inicio + DURACION_RESERVA_ANALISIS)
        return respuesta_ia([PROPUESTA_IA])

    simular_groq(responder)
    base = f"/api/solicitudes/{solicitud.id}"
    respuesta = client.post(
        f"{base}/analizar", headers={**cabeceras, "Idempotency-Key": str(uuid4())}
    )
    assert (respuesta.status_code, respuesta.json()["codigo"]) == (409, "ANALISIS_VENCIDO")
    assert db.scalar(select(func.count()).select_from(Propuesta)) == 0
    assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Análisis fallido"
    assert client.post(
        f"{base}/incidencias", headers={**cabeceras, "Idempotency-Key": str(uuid4())},
        json=ALTA_MANUAL,
    ).status_code == 201


@pytest.mark.parametrize("via", ["incidencias", "analizar"])
def test_reserva_abandonada_se_recupera_desde_manual_o_analisis(wf04_api, simular_groq, via):
    client, db, usuario, proyecto, estados, cabeceras = wf04_api
    solicitud = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "En análisis")])
    clave_original = uuid4()
    intento = Historial(
        id_solicitud_inicial=solicitud.id, id_usuario=usuario.id,
        tipo_accion=ANALISIS_EN_CURSO, clave_idempotencia=clave_original,
        fecha_accion=utc_now() - DURACION_RESERVA_ANALISIS,
    )
    db.add(intento)
    db.commit()
    ruta = f"/api/solicitudes/{solicitud.id}/{via}"
    if via == "analizar":
        anterior = client.post(ruta, headers={**cabeceras, "Idempotency-Key": str(clave_original)})
        assert anterior.json()["codigo"] == "INTENTO_ANALISIS_FINALIZADO"
        assert nombre_estado(db, db.get(SolicitudInicial, solicitud.id).id_estado) == "Análisis fallido"
        simular_groq(lambda _: respuesta_ia([PROPUESTA_IA]))
        respuesta = client.post(ruta, headers={**cabeceras, "Idempotency-Key": str(uuid4())})
    else:
        respuesta = client.post(
            ruta, headers={**cabeceras, "Idempotency-Key": str(uuid4())}, json=ALTA_MANUAL,
        )
    assert respuesta.status_code == 201
    assert db.get(Historial, intento.id).tipo_accion == wf04.ANALISIS_FALLO_RECUPERABLE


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
    ruta_analisis = f"/api/solicitudes/{solicitud.id}/analizar"
    assert client.post(
        ruta_analisis, headers={**cabeceras_otro, "Idempotency-Key": str(uuid4())}
    ).status_code == 404
    assert client.post(
        ruta_analisis, headers={"Origin": ORIGEN, "Idempotency-Key": str(uuid4())}
    ).status_code == 401
    assert client.get(f"/api/solicitudes/{solicitud.id}/incidencias", headers=cabeceras_otro).status_code == 404
    assert client.get("/api/solicitudes", headers=cabeceras_otro).json()["solicitudes"] == []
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
    sin_propuestas = crear_solicitud(db, usuario, proyecto, estados[("solicitud_inicial", "Ingresado")])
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

    listado = client.get("/api/solicitudes", headers=cabeceras)
    assert listado.status_code == 200
    resumen = {
        fila["id"]: (fila["totalPropuestas"], fila["propuestasPendientes"])
        for fila in listado.json()["solicitudes"]
    }
    assert resumen == {str(solicitud.id): (2, 1), str(sin_propuestas.id): (0, 0)}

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

    listado = client.get("/api/solicitudes", headers=cabeceras)
    assert listado.status_code == 200
    resumen = listado.json()["solicitudes"][0]
    assert (resumen["totalPropuestas"], resumen["propuestasPendientes"]) == (1, 0)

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

    lectura = client.get(f"/api/solicitudes/{solicitud.id}/incidencias", headers=cabeceras)
    assert lectura.status_code == 200
    assert lectura.json() == [creada.json()]
    resumen = client.get("/api/solicitudes", headers=cabeceras).json()["solicitudes"][0]
    assert resumen["tieneIncidenciaManual"] is True
    assert (resumen["totalPropuestas"], resumen["propuestasPendientes"]) == (0, 0)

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


@pytest.mark.parametrize("repite_clave", [True, False])
def test_analisis_concurrente_hace_una_sola_llamada_y_no_duplica(
    postgres_wf04, simular_groq, repite_clave
):
    engine = postgres_wf04
    with Session(engine) as db:
        organizacion = Organizacion(
            nombre="Organización ficticia", autoriza_ia_externa=True
        )
        usuario = Usuario(nombre="Ana", apellido="Prueba", email="ana@ejemplo.test", password_hash="sin-login")
        db.add_all([organizacion, usuario])
        db.flush()
        proyecto = Proyecto(nombre="Proyecto ficticio", id_organizacion=organizacion.id)
        ingresado = Estado(nombre="Ingresado", categoria="solicitud_inicial")
        db.add_all([
            proyecto, ingresado,
            Estado(nombre="En análisis", categoria="solicitud_inicial"),
            Estado(nombre="En revisión", categoria="solicitud_inicial"),
            Estado(nombre="Pendiente", categoria="propuesta"),
        ])
        db.flush()
        solicitud = SolicitudInicial(
            id_proyecto=proyecto.id, id_usuario_registrado=usuario.id,
            nombre_reportante="Ana Prueba", funcion_reportante="Analista",
            msj_original="Mensaje ficticio", id_estado=ingresado.id,
            clave_idempotencia=uuid4(), incluye_datos_enmascarados=False,
        )
        db.add(solicitud)
        db.flush()
        id_solicitud, id_usuario = solicitud.id, usuario.id
        db.commit()

    llamada_iniciada = Event()
    entregar_respuesta = Event()
    llamadas = []

    def responder(_):
        llamadas.append(1)
        llamada_iniciada.set()
        assert entregar_respuesta.wait(timeout=10)
        return respuesta_ia([PROPUESTA_IA])

    simular_groq(responder)
    clave = uuid4()

    def analizar(idempotencia):
        with Session(engine, autoflush=False) as db:
            return analizar_solicitud(db, id_solicitud, id_usuario, idempotencia)

    with ThreadPoolExecutor(max_workers=2) as pool:
        primera = pool.submit(analizar, clave)
        try:
            assert llamada_iniciada.wait(timeout=10)
            segunda = pool.submit(analizar, clave if repite_clave else uuid4())
            with pytest.raises(APIError) as error:
                segunda.result(timeout=5)
            assert error.value.codigo == "ANALISIS_EN_CURSO"
            with Session(engine, autoflush=False) as db, pytest.raises(APIError) as manual:
                registrar_incidencia_manual(
                    db, id_solicitud, id_usuario, uuid4(), IncidenciaManual(**ALTA_MANUAL)
                )
            assert manual.value.codigo == "CONTINUIDAD_MANUAL_NO_PERMITIDA"
        finally:
            entregar_respuesta.set()
        assert primera.result(timeout=10) is True

    assert analizar(clave) is False
    assert len(llamadas) == 1
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Propuesta)) == 1
        assert db.scalar(select(func.count()).select_from(Incidencia)) == 0
