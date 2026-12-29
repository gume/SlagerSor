from __future__ import annotations

import logging
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from slagersor.config import get_settings
from slagersor.db import Base
import slagersor.models  # noqa: F401 - register models with metadata

config = context.config

# In the web app/CLI the root logger already has the persistent SlágerSor
# handlers attached. Running alembic.ini's fileConfig would replace them and
# disable existing loggers, silencing uvicorn access/startup logs afterwards.
if config.config_file_name is not None and not logging.getLogger().handlers:
    fileConfig(config.config_file_name)

settings = get_settings()
target_url = config.attributes.get("database_url") or settings.database_url
config.set_main_option("sqlalchemy.url", target_url.replace("%", "%%"))
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
