"""Persist repository selections independently from future sync results."""
from alembic import op
import sqlalchemy as sa

revision = "0002_repos"
down_revision = "0001_identity"


def upgrade():
    op.create_table("repos",
        sa.Column("id", sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("github_id", sa.BigInteger, nullable=False),
        sa.Column("full_name", sa.Text, nullable=False),
        sa.Column("head_sha", sa.Text),
        sa.Column("synced_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "github_id", name="uq_repo_owner_github"))


def downgrade():
    op.drop_table("repos")
