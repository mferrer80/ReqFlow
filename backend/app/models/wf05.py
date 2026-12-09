from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TipoTrabajo(Base):
    __tablename__ = "tipoTrabajo"
    __table_args__ = (
        UniqueConstraint("nombre", name="uq_tipoTrabajo_nombre"),
        Index("ix_tipoTrabajo_activo_nombre", "activo", "nombre"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    nombre: Mapped[str] = mapped_column(String(50), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text)
    activo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Resolucion(Base):
    __tablename__ = "resolucion"
    __table_args__ = (
        UniqueConstraint("idIncidencia", name="uq_resolucion_incidencia"),
        CheckConstraint(
            "length(trim(descripcion)) > 0",
            name="ck_resolucion_descripcion_no_vacia",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    id_incidencia: Mapped[UUID] = mapped_column(
        "idIncidencia", Uuid, ForeignKey("incidencia.id"), nullable=False
    )
    id_usuario: Mapped[UUID] = mapped_column(
        "idUsuario", Uuid, ForeignKey("usuario.id"), nullable=False
    )
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    id_tipo_trabajo: Mapped[UUID] = mapped_column(
        "idTipoTrabajo", Uuid, ForeignKey("tipoTrabajo.id"), nullable=False
    )
    fecha_resolucion: Mapped[datetime] = mapped_column(
        "fechaResolucion",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
