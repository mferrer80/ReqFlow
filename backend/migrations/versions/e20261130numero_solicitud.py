"""Assign stable public numbers to existing and new requests."""

import sqlalchemy as sa
from alembic import op

revision = "e20261130numero_solicitud"
down_revision = "d20261130estados_solicitud"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("solicitud_inicial", sa.Column("numero", sa.BigInteger(), nullable=True))
    op.execute("""
        WITH orden AS (
            SELECT id, row_number() OVER (ORDER BY "fechaRegistro", id) AS numero
            FROM solicitud_inicial
        )
        UPDATE solicitud_inicial AS solicitud
        SET numero = orden.numero
        FROM orden
        WHERE solicitud.id = orden.id
    """)
    op.alter_column("solicitud_inicial", "numero", nullable=False)
    op.execute("""
        ALTER TABLE solicitud_inicial ALTER COLUMN numero ADD GENERATED ALWAYS AS IDENTITY
    """)
    op.execute("""
        SELECT setval(
            pg_get_serial_sequence('solicitud_inicial', 'numero'),
            COALESCE(max(numero), 1),
            max(numero) IS NOT NULL
        )
        FROM solicitud_inicial
    """)
    op.create_unique_constraint("uq_solicitud_numero", "solicitud_inicial", ["numero"])


def downgrade() -> None:
    op.drop_constraint("uq_solicitud_numero", "solicitud_inicial", type_="unique")
    op.drop_column("solicitud_inicial", "numero")
