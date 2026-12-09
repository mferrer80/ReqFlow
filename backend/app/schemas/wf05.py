from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from app.schemas.solicitudes import SolicitudNumerada


TextoRequerido = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class TipoTrabajoOut(BaseModel):
    id: UUID
    nombre: str
    descripcion: str | None


class ProyectoOut(BaseModel):
    id: UUID
    nombre: str


class ActorOut(BaseModel):
    id: UUID
    nombre: str
    apellido: str


class IncidenciaResumenOut(BaseModel):
    id: UUID
    idSolicitudInicial: UUID
    idPropuesta: UUID | None
    solicitud: SolicitudNumerada
    proyecto: ProyectoOut
    titulo: str
    tipo: str
    estado: str
    prioridad: str | None
    idResponsable: UUID | None
    responsable: ActorOut | None
    fechaRegistro: datetime


class HistorialIncidenciaOut(BaseModel):
    id: UUID
    actor: ActorOut
    fechaAccion: datetime
    tipoAccion: str
    estadoAnterior: str | None
    estadoNuevo: str | None


class ResolucionOut(BaseModel):
    id: UUID
    idIncidencia: UUID
    idUsuario: UUID
    actor: ActorOut
    solucionAplicada: str
    idTipoTrabajo: UUID
    tipoTrabajo: TipoTrabajoOut
    fechaResolucion: datetime


class IncidenciaDetalleOut(IncidenciaResumenOut):
    descripcion: str
    fechaUltMod: datetime
    resolucion: ResolucionOut | None
    historial: list[HistorialIncidenciaOut]


class IncidenciasListadoOut(BaseModel):
    incidencias: list[IncidenciaResumenOut]


class CambiarEstadoIncidencia(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estado: Literal["En curso"]


class ResolucionAlta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    solucionAplicada: TextoRequerido
    idTipoTrabajo: UUID

    @field_validator("solucionAplicada")
    @classmethod
    def validar_solucion(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("La solución contiene caracteres no válidos.")
        return value
