from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Propuesta(Base):
    __tablename__ = "propuesta_ia"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_propuesta_version_positiva"),
        Index("ix_propuesta_solicitud_estado", "idSolicitudInicial", "idEstado"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    id_solicitud_inicial: Mapped[UUID] = mapped_column(
        "idSolicitudInicial", Uuid, ForeignKey("solicitud_inicial.id"), nullable=False
    )
    titulo: Mapped[str] = mapped_column(Text, nullable=False)
    tipo: Mapped[str] = mapped_column(Text, nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    preguntas_sugeridas: Mapped[list[str] | None] = mapped_column("preguntasSugeridas", JSON)
    fecha_analisis: Mapped[datetime] = mapped_column(
        "fechaAnalisis", DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    id_estado: Mapped[UUID] = mapped_column(
        "idEstado", Uuid, ForeignKey("estado.id"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod", DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )


class Incidencia(Base):
    __tablename__ = "incidencia"
    __table_args__ = (
        UniqueConstraint("idPropuesta", name="uq_incidencia_propuesta"),
        Index("ix_incidencia_solicitud_estado", "idSolicitudInicial", "idEstado"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    id_solicitud_inicial: Mapped[UUID] = mapped_column(
        "idSolicitudInicial", Uuid, ForeignKey("solicitud_inicial.id"), nullable=False
    )
    id_propuesta: Mapped[UUID | None] = mapped_column(
        "idPropuesta", Uuid, ForeignKey("propuesta_ia.id")
    )
    titulo: Mapped[str] = mapped_column(Text, nullable=False)
    tipo: Mapped[str] = mapped_column(Text, nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    id_estado: Mapped[UUID] = mapped_column(
        "idEstado", Uuid, ForeignKey("estado.id"), nullable=False
    )
    prioridad: Mapped[str | None] = mapped_column(Text)
    id_responsable: Mapped[UUID | None] = mapped_column(
        "idResponsable", Uuid, ForeignKey("usuario.id")
    )
    fecha_registro: Mapped[datetime] = mapped_column(
        "fechaRegistro", DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod", DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )


class Aclaracion(Base):
    __tablename__ = "aclaracion"
    __table_args__ = (Index("ix_aclaracion_solicitud_fecha", "idSolicitudInicial", "fechaRegistro"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    id_solicitud_inicial: Mapped[UUID] = mapped_column(
        "idSolicitudInicial", Uuid, ForeignKey("solicitud_inicial.id"), nullable=False
    )
    id_usuario: Mapped[UUID] = mapped_column("idUsuario", Uuid, ForeignKey("usuario.id"), nullable=False)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    fecha_registro: Mapped[datetime] = mapped_column(
        "fechaRegistro", DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod", DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )
