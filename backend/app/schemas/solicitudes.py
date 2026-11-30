from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator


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


class ReciboSolicitud(BaseModel):
    id: UUID
    idProyecto: UUID
    estado: Literal["Ingresado"] = "Ingresado"
    fechaRegistro: datetime
    incluyeDatosEnmascarados: bool
