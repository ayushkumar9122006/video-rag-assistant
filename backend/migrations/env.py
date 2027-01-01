from alembic import context

import app.database.models  # noqa: F401
from app.database.base import Base
from app.database.session import get_engine

with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
