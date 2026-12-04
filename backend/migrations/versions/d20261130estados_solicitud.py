"""Complete the initial request status catalog defined by the MVP."""

from uuid import UUID

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

revision = "d20261130estados_solicitud"
down_revision = "c20261129solicitud"
branch_labels = None
depends_on = None

estado = sa.table(
    "estado",
    sa.column("id", sa.Uuid()),
    sa.column("nombre", sa.String()),
    sa.column("categoria", sa.String()),
)

ESTADOS = {
    UUID("abe5a84e-7b5b-4f74-80f2-61cafd00ae8d"): "En análisis",
    UUID("c090766f-875c-48fa-a79e-f56a24d6e554"): "En revisión",
    UUID("97e5549c-676e-48e1-bd6c-5c0ed1b05a18"): "Revisión finalizada",
    UUID("f1ab6c4a-356c-451a-b52a-add2101cd619"): "Análisis fallido",
}


def upgrade() -> None:
    op.execute(
        insert(estado).values([
            {"id": id_estado, "nombre": nombre, "categoria": "solicitud_inicial"}
            for id_estado, nombre in ESTADOS.items()
        ]).on_conflict_do_nothing(index_elements=["categoria", "nombre"])
    )


def downgrade() -> None:
    op.execute(estado.delete().where(estado.c.id.in_(list(ESTADOS))))
