"""Additive schema for local authentication and project authorization.

Revision ID: a20261129auth
Revises:
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa


revision = "a20261129auth"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organizacion",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.String(length=160), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("autorizaIAExterna", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("activo", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("fechaRegistro", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre", name="uq_organizacion_nombre"),
    )
    op.create_table(
        "rol",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.String(length=80), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre", name="uq_rol_nombre"),
    )
    op.create_table(
        "usuario",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("apellido", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("passwordHash", sa.String(length=255), nullable=False),
        sa.Column("activo", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("fechaRegistro", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("fechaUltAcceso", sa.DateTime(timezone=True), nullable=True),
        sa.Column("debeCambiarPassword", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("passwordTemporalVence", sa.DateTime(timezone=True), nullable=True),
        sa.Column("passwordTemporalUsadaEn", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_usuario_email_global"),
    )
    op.create_table(
        "proyecto",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.String(length=160), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("activo", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("fechaRegistro", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("idOrganizacion", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["idOrganizacion"], ["organizacion.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idOrganizacion", "nombre", name="uq_proyecto_organizacion_nombre"),
    )
    op.create_index("ix_proyecto_organizacion_activo", "proyecto", ["idOrganizacion", "activo"])
    op.create_table(
        "usuarioRol",
        sa.Column("idUsuario", sa.Uuid(), nullable=False),
        sa.Column("idRol", sa.Uuid(), nullable=False),
        sa.Column("idOrganizacion", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["idOrganizacion"], ["organizacion.id"]),
        sa.ForeignKeyConstraint(["idRol"], ["rol.id"]),
        sa.ForeignKeyConstraint(["idUsuario"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("idUsuario", "idRol", "idOrganizacion"),
    )
    op.create_index("ix_usuarioRol_org_usuario", "usuarioRol", ["idOrganizacion", "idUsuario"])
    op.create_index("ix_usuarioRol_usuario_org", "usuarioRol", ["idUsuario", "idOrganizacion"])
    op.create_table(
        "usuarioProyecto",
        sa.Column("idUsuario", sa.Uuid(), nullable=False),
        sa.Column("idProyecto", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["idProyecto"], ["proyecto.id"]),
        sa.ForeignKeyConstraint(["idUsuario"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("idUsuario", "idProyecto"),
    )
    op.create_index("ix_usuarioProyecto_proyecto", "usuarioProyecto", ["idProyecto"])
    op.create_table(
        "sesion",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("idUsuario", sa.Uuid(), nullable=False),
        sa.Column("tokenHash", sa.String(length=64), nullable=False),
        sa.Column("creadaEn", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("ultimaActividad", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("revocadaEn", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["idUsuario"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tokenHash"),
    )
    op.create_index("ix_sesion_usuario_revocada", "sesion", ["idUsuario", "revocadaEn"])
    op.create_table(
        "intentoAcceso",
        sa.Column("emailNormalizado", sa.String(length=320), nullable=False),
        sa.Column("fallosConsecutivos", sa.Integer(), server_default="0", nullable=False),
        sa.Column("ultimoFallo", sa.DateTime(timezone=True), nullable=True),
        sa.Column("proximoIntentoPermitido", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('"fallosConsecutivos" >= 0', name="ck_intentoAcceso_fallos_no_negativos"),
        sa.PrimaryKeyConstraint("emailNormalizado"),
    )
    op.create_index("ix_intentoAcceso_proximo", "intentoAcceso", ["proximoIntentoPermitido"])


def downgrade() -> None:
    raise RuntimeError(
        "Esta migración es solo aditiva; no se permite eliminar su esquema automáticamente."
    )
