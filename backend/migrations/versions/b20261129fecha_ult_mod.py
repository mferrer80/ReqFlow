"""Add the A5 last-modified timestamp to the authentication schema.

Revision ID: b20261129fecha
Revises: a20261129auth
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa


revision = "b20261129fecha"
down_revision = "a20261129auth"
branch_labels = None
depends_on = None


_TABLES = (
    "organizacion",
    "usuario",
    "rol",
    "usuarioRol",
    "proyecto",
    "usuarioProyecto",
    "sesion",
    "intentoAcceso",
)


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(
            table,
            sa.Column(
                "fechaUltMod",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )


def downgrade() -> None:
    raise RuntimeError(
        "Esta migración es solo aditiva; no se permite eliminar columnas automáticamente."
    )
