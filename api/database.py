import os
from functools import lru_cache

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = sa.Column(sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()"))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    github_id = sa.Column(sa.BigInteger, unique=True, nullable=False)
    login = sa.Column(sa.Text, nullable=False)
    degree = sa.Column(sa.Text)
    grad_year = sa.Column(sa.SmallInteger)
    location = sa.Column(sa.Text)
    role = sa.Column(sa.Text)
    encrypted_token = sa.Column(sa.LargeBinary)
    evidence_version = sa.Column(sa.Integer, nullable=False, server_default="0")


class Repository(Base):
    __tablename__ = "repos"
    __table_args__ = (sa.UniqueConstraint("user_id", "github_id", name="uq_repo_owner_github"),)
    id = sa.Column(sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()"))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    user_id = sa.Column(sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    github_id = sa.Column(sa.BigInteger, nullable=False)
    full_name = sa.Column(sa.Text, nullable=False)
    head_sha = sa.Column(sa.Text)
    synced_at = sa.Column(sa.DateTime(timezone=True))


class LoginSession(Base):
    __tablename__ = "sessions"
    id = sa.Column(sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()"))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    user_id = sa.Column(sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = sa.Column(sa.Text, unique=True, nullable=False)
    expires_at = sa.Column(sa.DateTime(timezone=True), nullable=False)
    revoked_at = sa.Column(sa.DateTime(timezone=True))


@lru_cache
def engine():
    url = sa.URL.create("postgresql+psycopg", username=os.environ["POSTGRES_USER"],
                        password=os.environ["POSTGRES_PASSWORD"], host=os.getenv("DB_HOST", "db"),
                        database=os.environ["POSTGRES_DB"])
    return sa.create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


def get_session():
    with Session(engine()) as session:
        yield session


def ready():
    with engine().connect() as conn:
        return conn.scalar(sa.text("""
            SELECT to_regclass('public.users') IS NOT NULL
               AND to_regclass('public.sessions') IS NOT NULL
               AND to_regclass('public.repos') IS NOT NULL
               AND EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')
        """))
