"""Add incidence follow-up and resolution for WF-05."""

from uuid import UUID

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert


revision = "h20261208wf05"
down_revision = "g20261202propuesta_ia"
branch_labels = None
depends_on = None

ESTADOS = [
    (UUID("d9523fe9-6788-5baa-9bd1-afb14981cd5a"), "En curso"),
    (UUID("e8ece4f8-343f-57b8-b490-cc4f7392c431"), "Resuelta"),
]

TIPOS_TRABAJO = [
    (UUID("3cbec9cc-4fc6-586c-82bb-4bbf8b444c3a"), "fix", "Corrección de errores"),
    (UUID("06cf23e6-f9ca-5e07-a7a6-bb2e21b341c9"), "feat", "Nuevas funcionalidades"),
    (UUID("2367e733-0c4c-5f7b-a3e9-64c5404a2fc3"), "refactorización", "Refactorización"),
    (UUID("31ea0c95-0d2c-5f26-b148-6a61dc01d212"), "documentación", "Documentación"),
    (UUID("f42c779a-babe-5c77-b1f0-551004bacddb"), "pruebas", "Pruebas"),
    (UUID("4dc21439-f94a-5fda-8072-8e00560d0d49"), "soporte", "Soporte"),
    (UUID("f1e13eab-5b75-5222-80fc-e4fc17ad3523"), "consultas", "Consultas"),
]


def upgrade() -> None:
    estado = sa.table(
        "estado",
        sa.column("id", sa.Uuid()),
        sa.column("nombre", sa.String()),
        sa.column("categoria", sa.String()),
    )
    op.execute(
        insert(estado)
        .values([
            {"id": id_estado, "nombre": nombre, "categoria": "incidencia"}
            for id_estado, nombre in ESTADOS
        ])
        .on_conflict_do_nothing(index_elements=["categoria", "nombre"])
    )

    op.create_table(
        "tipoTrabajo",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("nombre", sa.String(length=50), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "fechaUltMod",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("nombre", name="uq_tipoTrabajo_nombre"),
    )
    op.create_index(
        "ix_tipoTrabajo_activo_nombre", "tipoTrabajo", ["activo", "nombre"]
    )

    tipo_trabajo = sa.table(
        "tipoTrabajo",
        sa.column("id", sa.Uuid()),
        sa.column("nombre", sa.String()),
        sa.column("descripcion", sa.Text()),
    )
    op.execute(
        insert(tipo_trabajo)
        .values([
            {"id": id_tipo, "nombre": nombre, "descripcion": descripcion}
            for id_tipo, nombre, descripcion in TIPOS_TRABAJO
        ])
        .on_conflict_do_nothing(index_elements=["nombre"])
    )

    op.create_table(
        "resolucion",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "idIncidencia",
            sa.Uuid(),
            sa.ForeignKey("incidencia.id"),
            nullable=False,
        ),
        sa.Column("idUsuario", sa.Uuid(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column(
            "idTipoTrabajo",
            sa.Uuid(),
            sa.ForeignKey("tipoTrabajo.id"),
            nullable=False,
        ),
        sa.Column(
            "fechaResolucion",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "fechaUltMod",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("idIncidencia", name="uq_resolucion_incidencia"),
        sa.CheckConstraint(
            "length(trim(descripcion)) > 0",
            name="ck_resolucion_descripcion_no_vacia",
        ),
    )

    op.add_column("historial", sa.Column("idEstadoAnterior", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_historial_estado_anterior",
        "historial",
        "estado",
        ["idEstadoAnterior"],
        ["id"],
    )
    op.add_column("historial", sa.Column("idEstadoNuevo", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_historial_estado_nuevo",
        "historial",
        "estado",
        ["idEstadoNuevo"],
        ["id"],
    )
    op.create_index(
        "ix_historial_incidencia_fecha",
        "historial",
        ["idIncidencia", "fechaAccion"],
    )

    op.execute(
        sa.text(
            'UPDATE "historial" AS h '
            'SET "idEstadoNuevo" = i."idEstado" '
            'FROM "incidencia" AS i '
            'WHERE h."idIncidencia" = i.id '
            'AND h."tipoAccion" IN '
            "('Propuesta confirmada', 'Incidencia manual registrada')"
        )
    )


def downgrade() -> None:
    raise RuntimeError(
        "Esta migración es aditiva; no se eliminan resoluciones ni tipos de trabajo automáticamente."
    )
