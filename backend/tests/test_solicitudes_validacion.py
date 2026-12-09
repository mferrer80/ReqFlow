from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.solicitudes import SolicitudAlta
from app.services.enmascaramiento import proteger_mensaje


@pytest.fixture
def datos() -> dict:
    return {
        "idProyecto": str(uuid4()),
        "nombreReportante": "  Ana Ejemplo  ",
        "funcionReportante": " Operadora ",
        "msjOriginal": "  Texto del pedido.\nSegunda línea.  ",
    }


def test_conserva_el_mensaje_y_recorta_nombre_y_funcion(datos):
    alta = SolicitudAlta.model_validate(datos)
    assert alta.nombreReportante == "Ana Ejemplo"
    assert alta.funcionReportante == "Operadora"
    assert alta.msjOriginal == datos["msjOriginal"]


@pytest.mark.parametrize("campo", ["idProyecto", "nombreReportante", "funcionReportante", "msjOriginal"])
def test_rechaza_campos_ausentes_y_en_blanco(datos, campo):
    with pytest.raises(ValidationError):
        SolicitudAlta.model_validate({**datos, campo: " \t\n "})
    del datos[campo]
    with pytest.raises(ValidationError):
        SolicitudAlta.model_validate(datos)


@pytest.mark.parametrize(
    ("campo", "limite"),
    [("nombreReportante", 160), ("funcionReportante", 120), ("msjOriginal", 8000)],
)
def test_limites_en_caracteres(datos, campo, limite):
    assert getattr(SolicitudAlta.model_validate({**datos, campo: "á" * limite}), campo) == "á" * limite
    with pytest.raises(ValidationError):
        SolicitudAlta.model_validate({**datos, campo: "á" * (limite + 1)})


@pytest.mark.parametrize("extra", ["idUsuarioRegistrado", "estado", "adjuntos"])
def test_rechaza_campos_fuera_del_contrato(datos, extra):
    with pytest.raises(ValidationError):
        SolicitudAlta.model_validate({**datos, extra: "dato no permitido"})


@pytest.mark.parametrize(
    ("mensaje", "esperado"),
    [
        ("Usuario: Ana\nContraseña: Ejemplo-Ficticio\nSigue fallando.",
         "Usuario: Ana\nContraseña: [DATO OCULTO]\nSigue fallando."),
        ('password="Solo para pruebas" y falla.', "password=[DATO OCULTO] y falla."),
        ("Conectá a <FTP://demo:secreto@ejemplo.test/inbox>.",
         "Conectá a <[DATO OCULTO]>."),
        ("FTP: servidor=ejemplo.test usuario=demo password=ficticia\nVolver a intentar.",
         "FTP: servidor=[DATO OCULTO] usuario=[DATO OCULTO] password=[DATO OCULTO]\nVolver a intentar."),
        ("servidor FTP: ejemplo.test\npuerto FTP=21",
         "servidor FTP: [DATO OCULTO]\npuerto FTP=[DATO OCULTO]"),
        ("FTP: ftp://demo:ejemplo@ejemplo.test", "FTP: [DATO OCULTO]"),
        ("FTP:\n  servidor: ejemplo.test\n  usuario: demo\nNota: depurar conexión.",
         "FTP:\n  servidor: [DATO OCULTO]\n  usuario: [DATO OCULTO]\nNota: depurar conexión."),
        ("ftp://demo:ejem'plo@ejemplo.test", "[DATO OCULTO]"),
        ('Contraseña: "clave incompleta\nError.', "Contraseña: [DATO OCULTO]\nError."),
        ("Clave: ejem'plo", "Clave: [DATO OCULTO]"),
    ],
)
def test_enmascara_los_datos_detectados(mensaje, esperado):
    assert proteger_mensaje(mensaje) == (esperado, True)
    assert proteger_mensaje(esperado) == (esperado, False)


def test_conserva_texto_comun():
    mensaje = "  El error aparece al cambiar la contraseña.\nNo se guardan los cambios. "
    assert proteger_mensaje(mensaje) == (mensaje, False)
