from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Organizacion(Base):
    __tablename__ = "organizacion"
    __table_args__ = (UniqueConstraint("nombre", name="uq_organizacion_nombre"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    autoriza_ia_externa: Mapped[bool] = mapped_column(
        "autorizaIAExterna", Boolean, nullable=False, default=False, server_default=false()
    )
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    fecha_registro: Mapped[datetime] = mapped_column(
        "fechaRegistro", DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Usuario(Base):
    __tablename__ = "usuario"
    __table_args__ = (UniqueConstraint("email", name="uq_usuario_email_global"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    apellido: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column("passwordHash", String(255), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    fecha_registro: Mapped[datetime] = mapped_column(
        "fechaRegistro", DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    fecha_ult_acceso: Mapped[datetime | None] = mapped_column(
        "fechaUltAcceso", DateTime(timezone=True), nullable=True
    )
    debe_cambiar_password: Mapped[bool] = mapped_column(
        "debeCambiarPassword", Boolean, nullable=False, default=False, server_default=false()
    )
    password_temporal_vence: Mapped[datetime | None] = mapped_column(
        "passwordTemporalVence", DateTime(timezone=True), nullable=True
    )
    password_temporal_usada_en: Mapped[datetime | None] = mapped_column(
        "passwordTemporalUsadaEn", DateTime(timezone=True), nullable=True
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Rol(Base):
    __tablename__ = "rol"
    __table_args__ = (UniqueConstraint("nombre", name="uq_rol_nombre"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
        onupdate=func.now(),
    )


class UsuarioRol(Base):
    __tablename__ = "usuarioRol"
    __table_args__ = (
        Index("ix_usuarioRol_org_usuario", "idOrganizacion", "idUsuario"),
        Index("ix_usuarioRol_usuario_org", "idUsuario", "idOrganizacion"),
    )

    id_usuario: Mapped[UUID] = mapped_column(
        "idUsuario", Uuid(as_uuid=True), ForeignKey("usuario.id"), primary_key=True
    )
    id_rol: Mapped[UUID] = mapped_column(
        "idRol", Uuid(as_uuid=True), ForeignKey("rol.id"), primary_key=True
    )
    id_organizacion: Mapped[UUID] = mapped_column(
        "idOrganizacion", Uuid(as_uuid=True), ForeignKey("organizacion.id"), primary_key=True
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Proyecto(Base):
    __tablename__ = "proyecto"
    __table_args__ = (
        UniqueConstraint("idOrganizacion", "nombre", name="uq_proyecto_organizacion_nombre"),
        Index("ix_proyecto_organizacion_activo", "idOrganizacion", "activo"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    fecha_registro: Mapped[datetime] = mapped_column(
        "fechaRegistro", DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    id_organizacion: Mapped[UUID] = mapped_column(
        "idOrganizacion", Uuid(as_uuid=True), ForeignKey("organizacion.id"), nullable=False
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
        onupdate=func.now(),
    )


class UsuarioProyecto(Base):
    __tablename__ = "usuarioProyecto"
    __table_args__ = (Index("ix_usuarioProyecto_proyecto", "idProyecto"),)

    id_usuario: Mapped[UUID] = mapped_column(
        "idUsuario", Uuid(as_uuid=True), ForeignKey("usuario.id"), primary_key=True
    )
    id_proyecto: Mapped[UUID] = mapped_column(
        "idProyecto", Uuid(as_uuid=True), ForeignKey("proyecto.id"), primary_key=True
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Sesion(Base):
    __tablename__ = "sesion"
    __table_args__ = (Index("ix_sesion_usuario_revocada", "idUsuario", "revocadaEn"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    id_usuario: Mapped[UUID] = mapped_column(
        "idUsuario", Uuid(as_uuid=True), ForeignKey("usuario.id"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(
        "tokenHash", String(64), nullable=False, unique=True
    )
    creada_en: Mapped[datetime] = mapped_column(
        "creadaEn", DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    ultima_actividad: Mapped[datetime] = mapped_column(
        "ultimaActividad", DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    revocada_en: Mapped[datetime | None] = mapped_column(
        "revocadaEn", DateTime(timezone=True), nullable=True
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
        onupdate=func.now(),
    )


class IntentoAcceso(Base):
    __tablename__ = "intentoAcceso"
    __table_args__ = (
        CheckConstraint('"fallosConsecutivos" >= 0', name="ck_intentoAcceso_fallos_no_negativos"),
        Index("ix_intentoAcceso_proximo", "proximoIntentoPermitido"),
    )

    email_normalizado: Mapped[str] = mapped_column(
        "emailNormalizado", String(320), primary_key=True
    )
    fallos_consecutivos: Mapped[int] = mapped_column(
        "fallosConsecutivos", Integer, nullable=False, default=0, server_default="0"
    )
    ultimo_fallo: Mapped[datetime | None] = mapped_column(
        "ultimoFallo", DateTime(timezone=True), nullable=True
    )
    proximo_intento_permitido: Mapped[datetime | None] = mapped_column(
        "proximoIntentoPermitido", DateTime(timezone=True), nullable=True
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod",
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
        onupdate=func.now(),
    )
