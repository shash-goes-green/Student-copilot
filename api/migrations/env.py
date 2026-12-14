from alembic import context
from database import Base, engine


def migrate():
    if context.is_offline_mode():
        context.configure(url="postgresql+psycopg://", literal_binds=True, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
        return
    connection = context.config.attributes.get("connection")
    if connection is not None:
        run(connection)
    else:
        with engine().connect() as conn:
            run(conn)


def run(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


migrate()
