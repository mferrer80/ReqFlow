from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, field_serializer, field_validator

LIMITE_DESCRIPCION = 120


class SolicitudAlta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idProyecto: UUID
    nombreReportante: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
    ]
    funcionReportante: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    msjOriginal: Annotated[str, StringConstraints(min_length=1, max_length=8000)]

    @field_validator("nombreReportante", "funcionReportante", "msjOriginal")
    @classmethod
    def validar_texto(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("El texto debe tener contenido válido.")
        return value


class SolicitudNumerada(BaseModel):
    id: UUID
    numero: int

    @field_serializer("numero")
    def serializar_numero(self, numero: int) -> str:
        return f"SOL{numero:06d}"


class ReciboSolicitud(SolicitudNumerada):
    idProyecto: UUID
    estado: Literal["Ingresado"] = "Ingresado"
    fechaRegistro: datetime
    incluyeDatosEnmascarados: bool


class OpcionSolicitud(BaseModel):
    id: UUID
    nombre: str


class ResumenSolicitud(SolicitudNumerada):
    idProyecto: UUID
    proyecto: str
    idEstado: UUID
    estado: str
    fechaRegistro: datetime


class DetalleSolicitud(ResumenSolicitud):
    nombreReportante: str
    funcionReportante: str
    msjOriginal: str
    incluyeDatosEnmascarados: bool


class SolicitudEnListado(ResumenSolicitud):
    descripcion: str
    totalPropuestas: int
    propuestasPendientes: int
    tieneIncidenciaManual: bool

    @field_validator("descripcion")
    @classmethod
    def resumir_mensaje(cls, mensaje: str) -> str:
        texto = " ".join(mensaje.split())
        if len(texto) <= LIMITE_DESCRIPCION:
            return texto
        return texto[: LIMITE_DESCRIPCION - 1].rstrip() + "…"


class ListadoSolicitudes(BaseModel):
    solicitudes: list[SolicitudEnListado]
    proyectos: list[OpcionSolicitud]
    estados: list[OpcionSolicitud]
