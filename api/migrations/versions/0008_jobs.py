"""Store normalized jobs and their provider identities."""
from alembic import op
import sqlalchemy as sa

revision = "0008_jobs"
down_revision = "0007_exclusions"


def upgrade():
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("employer", sa.Text, nullable=False),
        sa.Column("location", sa.Text),
        sa.Column("employment_type", sa.Text),
        sa.Column("experience", sa.Text),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("eligibility", sa.JSON, nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True)),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("apply_type", sa.Text, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False, server_default="1"),
        sa.CheckConstraint("status IN ('open','closed')", name="ck_job_status"),
        sa.CheckConstraint("apply_type IN ('external','unknown')", name="ck_job_apply_type"),
        sa.CheckConstraint("revision > 0", name="ck_job_revision"),
    )
    op.create_index("ix_jobs_user_id", "jobs", ["user_id"])
    op.create_index("ix_jobs_status_deadline", "jobs", ["status", "deadline"])
    op.create_table(
        "sources",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("job_id", sa.Uuid, sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.Text, nullable=False),
        sa.Column("external_key", sa.Text, nullable=False),
        sa.Column("url", sa.Text),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("provider IN ('greenhouse','lever','manual')", name="ck_source_provider"),
        sa.UniqueConstraint("provider", "external_key", name="uq_source_identity"),
    )
    op.create_index("ix_sources_job_id", "sources", ["job_id"])


def downgrade():
    op.drop_table("sources")
    op.drop_table("jobs")
