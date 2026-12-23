from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app import models
from app.core.config import get_settings
from app.db.base import Base

fileConfig(context.config.config_file_name, disable_existing_loggers=False)

engine = create_engine(get_settings().sqlalchemy_url())
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
