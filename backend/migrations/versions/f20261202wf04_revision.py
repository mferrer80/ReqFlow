"""Add the human review workflow for WF-04."""

from uuid import UUID

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

revision = "f20261202wf04_revision"
down_revision = "e20261130numero_solicitud"
branch_labels = None
depends_on = None

ESTADOS = [
    (UUID("d7116593-7f01-4f65-a9c0-6f4439c70211"), "Pendiente", "propuesta"),
    (UUID("48d337a8-9b62-4e75-bb35-5ee4d7157b21"), "Confirmada", "propuesta"),
    (UUID("b97871c2-5e55-4a77-8af1-e5fd0aa0bd31"), "Descartada", "propuesta"),
    (UUID("8ce7f4de-9d0c-4a76-8cc5-9ce42cb01841"), "Registrada", "incidencia"),
]


def upgrade() -> None:
    op.create_table(
        "propuesta",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "idSolicitudInicial", sa.Uuid(),
            sa.ForeignKey("solicitud_inicial.id"), nullable=False,
        ),
        sa.Column("titulo", sa.Text(), nullable=False),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("preguntasSugeridas", sa.JSON(), nullable=True),
        sa.Column("fechaAnalisis", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("idEstado", sa.Uuid(), sa.ForeignKey("estado.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("fechaUltMod", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("version >= 1", name="ck_propuesta_version_positiva"),
    )
    op.create_index(
        "ix_propuesta_solicitud_estado", "propuesta", ["idSolicitudInicial", "idEstado"]
    )

    op.create_table(
        "incidencia",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "idSolicitudInicial", sa.Uuid(),
            sa.ForeignKey("solicitud_inicial.id"), nullable=False,
        ),
        sa.Column("idPropuesta", sa.Uuid(), sa.ForeignKey("propuesta.id"), nullable=True),
        sa.Column("titulo", sa.Text(), nullable=False),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("idEstado", sa.Uuid(), sa.ForeignKey("estado.id"), nullable=False),
        sa.Column("prioridad", sa.Text(), nullable=True),
        sa.Column("idResponsable", sa.Uuid(), sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("fechaRegistro", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("fechaUltMod", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("idPropuesta", name="uq_incidencia_propuesta"),
    )
    op.create_index(
        "ix_incidencia_solicitud_estado", "incidencia", ["idSolicitudInicial", "idEstado"]
    )

    op.create_table(
        "aclaracion",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "idSolicitudInicial", sa.Uuid(),
            sa.ForeignKey("solicitud_inicial.id"), nullable=False,
        ),
        sa.Column("idUsuario", sa.Uuid(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("fechaRegistro", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("fechaUltMod", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_aclaracion_solicitud_fecha", "aclaracion", ["idSolicitudInicial", "fechaRegistro"]
    )

    op.add_column("historial", sa.Column("idPropuesta", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_historial_propuesta", "historial", "propuesta", ["idPropuesta"], ["id"]
    )
    op.add_column("historial", sa.Column("idIncidencia", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_historial_incidencia", "historial", "incidencia", ["idIncidencia"], ["id"]
    )
    op.add_column("historial", sa.Column("claveIdempotencia", sa.Uuid(), nullable=True))
    op.create_unique_constraint(
        "uq_historial_usuario_clave", "historial", ["idUsuario", "claveIdempotencia"]
    )

    estado = sa.table(
        "estado",
        sa.column("id", sa.Uuid()),
        sa.column("nombre", sa.String()),
        sa.column("categoria", sa.String()),
    )
    op.execute(
        insert(estado)
        .values([
            {"id": id_estado, "nombre": nombre, "categoria": categoria}
            for id_estado, nombre, categoria in ESTADOS
        ])
        .on_conflict_do_nothing(index_elements=["categoria", "nombre"])
    )


def downgrade() -> None:
    raise RuntimeError(
        "Esta migración es solo aditiva; no se permite eliminar propuestas, incidencias ni aclaraciones automáticamente."
    )
