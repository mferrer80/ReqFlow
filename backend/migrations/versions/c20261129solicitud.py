"""Create the WF-03 request, its initial state and registration history.

Revision ID: c20261129solicitud
Revises: b20261129fecha
"""

from uuid import UUID

from alembic import op
import sqlalchemy as sa

revision = "c20261129solicitud"
down_revision = "b20261129fecha"
branch_labels = None
depends_on = None


def upgrade() -> None:
    estado = op.create_table(
        "estado",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("nombre", sa.String(80), nullable=False),
        sa.Column("descripcion", sa.Text()),
        sa.Column("categoria", sa.String(80), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("fechaUltMod", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("categoria", "nombre", name="uq_estado_categoria_nombre"),
    )
    op.bulk_insert(
        estado,
        [{
            "id": UUID("b4a3b671-9a28-405d-8e29-480e3d37c540"),
            "nombre": "Ingresado",
            "categoria": "solicitud_inicial",
        }],
    )

    op.create_table(
        "solicitud_inicial",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("idProyecto", sa.Uuid(), sa.ForeignKey("proyecto.id"), nullable=False),
        sa.Column("idUsuarioRegistrado", sa.Uuid(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("nombreReportante", sa.String(160), nullable=False),
        sa.Column("funcionReportante", sa.String(120), nullable=False),
        sa.Column("msjOriginal", sa.Text(), nullable=False),
        sa.Column("fechaRegistro", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("idEstado", sa.Uuid(), sa.ForeignKey("estado.id"), nullable=False),
        sa.Column("claveIdempotencia", sa.Uuid(), nullable=False),
        sa.Column("incluyeDatosEnmascarados", sa.Boolean(), nullable=False),
        sa.Column("fechaUltMod", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "idUsuarioRegistrado", "claveIdempotencia", name="uq_solicitud_registrador_clave"
        ),
    )
    op.create_table(
        "historial",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("idSolicitudInicial", sa.Uuid(), sa.ForeignKey("solicitud_inicial.id"), nullable=False),
        sa.Column("idUsuario", sa.Uuid(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("tipoAccion", sa.String(80), nullable=False),
        sa.Column("fechaAccion", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("fechaUltMod", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    raise RuntimeError(
        "Esta migración es solo aditiva; no se permite eliminar solicitudes ni su historial automáticamente."
    )
