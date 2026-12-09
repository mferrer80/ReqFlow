from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, Identity, Index, String, Text, UniqueConstraint, Uuid, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Estado(Base):
    __tablename__ = "estado"
    __table_args__ = (UniqueConstraint("categoria", "nombre", name="uq_estado_categoria_nombre"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text)
    categoria: Mapped[str] = mapped_column(String(80), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod", DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )


class SolicitudInicial(Base):
    __tablename__ = "solicitud_inicial"
    __table_args__ = (
        UniqueConstraint(
            "idUsuarioRegistrado", "claveIdempotencia", name="uq_solicitud_registrador_clave"
        ),
        UniqueConstraint("numero", name="uq_solicitud_numero"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    numero: Mapped[int] = mapped_column(BigInteger, Identity(always=True))
    id_proyecto: Mapped[UUID] = mapped_column(
        "idProyecto", Uuid, ForeignKey("proyecto.id"), nullable=False
    )
    id_usuario_registrado: Mapped[UUID] = mapped_column(
        "idUsuarioRegistrado", Uuid, ForeignKey("usuario.id"), nullable=False
    )
    nombre_reportante: Mapped[str] = mapped_column("nombreReportante", String(160), nullable=False)
    funcion_reportante: Mapped[str] = mapped_column("funcionReportante", String(120), nullable=False)
    msj_original: Mapped[str] = mapped_column("msjOriginal", Text, nullable=False)
    fecha_registro: Mapped[datetime] = mapped_column(
        "fechaRegistro", DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    id_estado: Mapped[UUID] = mapped_column(
        "idEstado", Uuid, ForeignKey("estado.id"), nullable=False
    )
    clave_idempotencia: Mapped[UUID] = mapped_column("claveIdempotencia", Uuid, nullable=False)
    incluye_datos_enmascarados: Mapped[bool] = mapped_column(
        "incluyeDatosEnmascarados", Boolean, nullable=False
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod", DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )


class Historial(Base):
    __tablename__ = "historial"
    __table_args__ = (
        UniqueConstraint("idUsuario", "claveIdempotencia", name="uq_historial_usuario_clave"),
        Index("ix_historial_incidencia_fecha", "idIncidencia", "fechaAccion"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    id_solicitud_inicial: Mapped[UUID] = mapped_column(
        "idSolicitudInicial", Uuid, ForeignKey("solicitud_inicial.id"), nullable=False
    )
    id_usuario: Mapped[UUID] = mapped_column("idUsuario", Uuid, ForeignKey("usuario.id"), nullable=False)
    id_propuesta: Mapped[UUID | None] = mapped_column(
        "idPropuesta", Uuid, ForeignKey("propuesta_ia.id")
    )
    id_incidencia: Mapped[UUID | None] = mapped_column(
        "idIncidencia", Uuid, ForeignKey("incidencia.id")
    )
    id_estado_anterior: Mapped[UUID | None] = mapped_column(
        "idEstadoAnterior", Uuid, ForeignKey("estado.id")
    )
    id_estado_nuevo: Mapped[UUID | None] = mapped_column(
        "idEstadoNuevo", Uuid, ForeignKey("estado.id")
    )
    clave_idempotencia: Mapped[UUID | None] = mapped_column("claveIdempotencia", Uuid)
    tipo_accion: Mapped[str] = mapped_column("tipoAccion", String(80), nullable=False)
    fecha_accion: Mapped[datetime] = mapped_column(
        "fechaAccion", DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    fecha_ult_mod: Mapped[datetime] = mapped_column(
        "fechaUltMod", DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )
