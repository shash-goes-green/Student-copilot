import os
from functools import lru_cache

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Session, relationship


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


class Role(Base):
    __tablename__ = "roles"
    id = sa.Column(sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()"))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    name = sa.Column(sa.Text, unique=True, nullable=False)
    aliases = sa.Column(sa.JSON, nullable=False)


class TargetRole(Base):
    __tablename__ = "user_target_roles"
    __table_args__ = (
        sa.UniqueConstraint("user_id", "priority", name="uq_target_priority"),
        sa.UniqueConstraint("user_id", "name_key", name="uq_target_name"),
        sa.CheckConstraint("priority BETWEEN 1 AND 5", name="ck_target_priority"),
    )
    id = sa.Column(sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()"))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    user_id = sa.Column(sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id = sa.Column(sa.Uuid, sa.ForeignKey("roles.id"))
    name = sa.Column(sa.Text, nullable=False)
    name_key = sa.Column(sa.Text, nullable=False)
    priority = sa.Column(sa.SmallInteger, nullable=False)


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
    file_index = sa.Column(sa.JSON)
    analysis = sa.Column(sa.JSON)
    evidence = relationship("Evidence", lazy="selectin", order_by="Evidence.id")


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (
        sa.UniqueConstraint("repo_id", "fingerprint", name="uq_evidence_route"),
        sa.CheckConstraint("line > 0", name="ck_evidence_line"),
    )
    id = sa.Column(sa.Uuid, primary_key=True)
    repo_id = sa.Column(sa.Uuid, sa.ForeignKey("repos.id", ondelete="CASCADE"), nullable=False)
    fingerprint = sa.Column(sa.String(64), nullable=False)
    skill = sa.Column(sa.Text, nullable=False)
    path = sa.Column(sa.Text, nullable=False)
    sha = sa.Column(sa.String(40), nullable=False)
    line = sa.Column(sa.Integer, nullable=False)
    verified_blob = sa.Column(sa.String(40), nullable=False)
    excluded = sa.Column(sa.Boolean, nullable=False, server_default=sa.false())


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        sa.CheckConstraint("status IN ('open','closed')", name="ck_job_status"),
        sa.CheckConstraint("apply_type IN ('external','unknown')", name="ck_job_apply_type"),
        sa.CheckConstraint("revision > 0", name="ck_job_revision"),
        sa.Index("ix_jobs_status_deadline", "status", "deadline"),
    )
    id = sa.Column(sa.Uuid, primary_key=True)
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    user_id = sa.Column(sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title = sa.Column(sa.Text, nullable=False)
    employer = sa.Column(sa.Text, nullable=False)
    location = sa.Column(sa.Text)
    employment_type = sa.Column(sa.Text)
    experience = sa.Column(sa.Text)
    description = sa.Column(sa.Text, nullable=False)
    eligibility = sa.Column(sa.JSON, nullable=False)
    signals = sa.Column(sa.JSON)
    deadline = sa.Column(sa.DateTime(timezone=True))
    status = sa.Column(sa.Text, nullable=False)
    apply_type = sa.Column(sa.Text, nullable=False)
    revision = sa.Column(sa.Integer, nullable=False, server_default="1")
    sources = relationship("JobSource", lazy="selectin", order_by="JobSource.created_at")


class Skill(Base):
    __tablename__ = "skills"
    id = sa.Column(sa.Uuid, primary_key=True)
    slug = sa.Column(sa.Text, unique=True, nullable=False)
    name = sa.Column(sa.Text, nullable=False)
    category = sa.Column(sa.Text, nullable=False)
    aliases = sa.Column(sa.JSON, nullable=False)


class JobRequirement(Base):
    __tablename__ = "requirements"
    __table_args__ = (sa.CheckConstraint("priority IN ('required','preferred','mentioned')",
                                         name="ck_requirement_priority"),)
    job_id = sa.Column(sa.Uuid, sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    skill_id = sa.Column(sa.Uuid, sa.ForeignKey("skills.id"), primary_key=True)
    priority = sa.Column(sa.Text, nullable=False)
    original_text = sa.Column(sa.Text, nullable=False)
    source = sa.Column(sa.Text, nullable=False)
    line = sa.Column(sa.Integer, nullable=False)


class JobSource(Base):
    __tablename__ = "sources"
    __table_args__ = (
        sa.CheckConstraint("provider IN ('greenhouse','lever','manual')", name="ck_source_provider"),
        sa.UniqueConstraint("provider", "external_key", name="uq_source_identity"),
    )
    id = sa.Column(sa.Uuid, primary_key=True)
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    job_id = sa.Column(sa.Uuid, sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = sa.Column(sa.Text, nullable=False)
    external_key = sa.Column(sa.Text, nullable=False)
    url = sa.Column(sa.Text)
    last_seen = sa.Column(sa.DateTime(timezone=True), nullable=False)
    listed = sa.Column(sa.Boolean, nullable=False, server_default=sa.false())


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        sa.UniqueConstraint("user_id", "kind", "key", name="uq_task_key"),
        sa.CheckConstraint("state IN ('queued','running','succeeded','failed')", name="ck_task_state"),
        sa.Index("ix_task_due", "state", "due_at"),
    )
    id = sa.Column(sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()"))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    user_id = sa.Column(sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind = sa.Column(sa.Text, nullable=False)
    key = sa.Column(sa.Text, nullable=False)
    state = sa.Column(sa.Text, nullable=False, default="queued")
    attempts = sa.Column(sa.Integer, nullable=False, default=0)
    due_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    selections = sa.Column(sa.JSON, nullable=False)
    result = sa.Column(sa.JSON)
    error_code = sa.Column(sa.Text)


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
               AND to_regclass('public.roles') IS NOT NULL
               AND to_regclass('public.user_target_roles') IS NOT NULL
               AND to_regclass('public.tasks') IS NOT NULL
               AND to_regclass('public.evidence') IS NOT NULL
               AND to_regclass('public.jobs') IS NOT NULL
               AND to_regclass('public.skills') IS NOT NULL
               AND to_regclass('public.requirements') IS NOT NULL
               AND EXISTS (SELECT 1 FROM information_schema.columns
                           WHERE table_schema='public' AND table_name='jobs' AND column_name='signals')
               AND to_regclass('public.sources') IS NOT NULL
               AND EXISTS (SELECT 1 FROM information_schema.columns
                           WHERE table_schema='public' AND table_name='sources' AND column_name='listed')
               AND EXISTS (SELECT 1 FROM information_schema.columns
                           WHERE table_schema='public' AND table_name='evidence' AND column_name='excluded')
               AND EXISTS (SELECT 1 FROM information_schema.columns
                           WHERE table_schema='public' AND table_name='repos' AND column_name='analysis')
               AND EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')
        """))
