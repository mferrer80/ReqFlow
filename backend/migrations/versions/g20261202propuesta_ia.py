"""Align the proposal table name with the approved WF-04 schema."""

from alembic import op

revision = "g20261202propuesta_ia"
down_revision = "f20261202wf04_revision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.rename_table("propuesta", "propuesta_ia")


def downgrade() -> None:
    raise RuntimeError(
        "Esta migración conserva los datos y no admite renombrar la tabla automáticamente."
    )
