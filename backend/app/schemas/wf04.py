from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

TextoRequerido = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class PropuestaEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    titulo: TextoRequerido | None = None
    tipo: TextoRequerido | None = None
    descripcion: TextoRequerido | None = None
    preguntasSugeridas: list[TextoRequerido] | None = None

    @model_validator(mode="after")
    def validar_cambios(self):
        campos_editables = {"titulo", "tipo", "descripcion", "preguntasSugeridas"}
        if not self.model_fields_set.intersection(campos_editables):
            raise ValueError("Indicá al menos un campo para editar.")
        for campo in ("titulo", "tipo", "descripcion"):
            if campo in self.model_fields_set and getattr(self, campo) is None:
                raise ValueError("El campo debe contener texto.")
        return self


class DecisionPropuesta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)


class PropuestaOut(BaseModel):
    id: UUID
    idSolicitudInicial: UUID
    titulo: str
    tipo: str
    descripcion: str
    preguntasSugeridas: list[str] | None
    fechaAnalisis: datetime
    estado: str
    version: int


class ListadoPropuestas(BaseModel):
    propuestas: list[PropuestaOut]


class IncidenciaManual(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titulo: TextoRequerido
    tipo: TextoRequerido
    descripcion: TextoRequerido
    prioridad: TextoRequerido | None = None


class IncidenciaOut(BaseModel):
    id: UUID
    idSolicitudInicial: UUID
    idPropuesta: UUID | None
    titulo: str
    tipo: str
    descripcion: str
    estado: str
    prioridad: str | None
    idResponsable: UUID | None
    fechaRegistro: datetime


class AclaracionAlta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texto: TextoRequerido


class AclaracionOut(BaseModel):
    id: UUID
    idSolicitudInicial: UUID
    idUsuario: UUID
    texto: str
    fechaRegistro: datetime
