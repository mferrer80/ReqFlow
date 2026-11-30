import re

MARCADOR = "[DATO OCULTO]"
# Una comilla de cierre puede faltar en texto pegado.
_VALOR = (
    rf"""{re.escape(MARCADOR)}|"(?:\\.|[^"\\\r\n])*"?"""
    r"""|'(?:\\.|[^'\\\r\n])*'?|(?!["'])\S+"""
)
_SEPARADOR = r"(?:[ \t]*[:=][ \t]*|[ \t]+es[ \t]+)"
_PASSWORD = r"contrase(?:ñ|n)a|password|passwd|pwd|clave(?:[ \t]+de[ \t]+acceso)?"
_CAMPO_FTP = rf"servidor|host|usuario|username|user|{_PASSWORD}|puerto|port"
_URL_FTP = re.compile(r"""\b(?:ftp|ftps|sftp)://[^\s<>"]+""", re.IGNORECASE)
_ETIQUETA = re.compile(
    rf"(?P<etiqueta>\b(?:ftp[ \t]+(?:{_CAMPO_FTP})|"
    rf"(?:{_CAMPO_FTP})[ \t]+ftp|{_PASSWORD})\b{_SEPARADOR})(?P<valor>{_VALOR})",
    re.IGNORECASE,
)
_BLOQUE_FTP = re.compile(
    r"(?P<etiqueta>\b(?:ftp|ftps|sftp)[ \t]*:[ \t]*)(?P<datos>[^\r\n]*)"
    rf"(?P<continuacion>(?:\r?\n[ \t]*(?:{_CAMPO_FTP})\b{_SEPARADOR}[^\r\n]+)*)",
    re.IGNORECASE,
)
_ATRIBUTO_FTP = re.compile(
    rf"(?P<etiqueta>\b(?:{_CAMPO_FTP})\b{_SEPARADOR})(?P<valor>{_VALOR})",
    re.IGNORECASE,
)


def _ocultar_valor(match: re.Match[str]) -> str:
    return match["etiqueta"] + MARCADOR


def _ocultar_bloque_ftp(match: re.Match[str]) -> str:
    datos = match["datos"]
    if not _ATRIBUTO_FTP.match(datos):
        datos = re.sub(_VALOR, MARCADOR, datos, count=1)
    return match["etiqueta"] + _ATRIBUTO_FTP.sub(_ocultar_valor, datos + match["continuacion"])


def proteger_mensaje(mensaje: str) -> tuple[str, bool]:
    protegido = _URL_FTP.sub(MARCADOR, mensaje)
    protegido = _BLOQUE_FTP.sub(_ocultar_bloque_ftp, protegido)
    protegido = _ETIQUETA.sub(_ocultar_valor, protegido)
    return protegido, protegido != mensaje
