import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.db import parse_database_url
from app.db.base import Base
import app.models  # noqa: F401 - registers model metadata for Alembic.

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

database_url = parse_database_url(
    os.environ.get("DATABASE_URL", config.get_main_option("sqlalchemy.url"))
)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        database_url,
        poolclass=pool.NullPool,
        hide_parameters=True,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
