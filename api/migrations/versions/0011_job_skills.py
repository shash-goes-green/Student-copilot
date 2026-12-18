"""Populate canonical skills and evidence for existing listings."""
from alembic import op
import sqlalchemy as sa

from skill_rules_v1 import CATALOG, extract

revision = "0011_job_skills"
down_revision = "0010_job_signals"


def upgrade():
    skills = op.create_table(
        "skills",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("slug", sa.Text, unique=True, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("aliases", sa.JSON, nullable=False),
    )
    requirements = op.create_table(
        "requirements",
        sa.Column("job_id", sa.Uuid, sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("skill_id", sa.Uuid, sa.ForeignKey("skills.id"), primary_key=True),
        sa.Column("priority", sa.Text, nullable=False),
        sa.Column("original_text", sa.Text, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("line", sa.Integer, nullable=False),
        sa.CheckConstraint("priority IN ('required','preferred','mentioned')", name="ck_requirement_priority"),
    )
    db = op.get_bind()
    db.execute(skills.insert(), list(CATALOG.values()))
    jobs = sa.table("jobs", sa.column("id", sa.Uuid), sa.column("title"), sa.column("description"))
    for job in db.execute(sa.select(jobs)):
        rows = [dict(job_id=job.id, skill_id=CATALOG[slug]["id"], **item)
                for slug, item in extract(job.title, job.description).items()]
        if rows:
            db.execute(requirements.insert(), rows)


def downgrade():
    op.drop_table("requirements")
    op.drop_table("skills")
