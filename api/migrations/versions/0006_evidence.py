"""Keep the original route citation independently of the latest report."""
from alembic import op
import sqlalchemy as sa

revision = "0006_evidence"
down_revision = "0005_analysis"


def upgrade():
    op.create_table(
        "evidence",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("repo_id", sa.Uuid, sa.ForeignKey("repos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("skill", sa.Text, nullable=False),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("sha", sa.String(40), nullable=False),
        sa.Column("line", sa.Integer, nullable=False),
        sa.Column("verified_blob", sa.String(40), nullable=False),
        sa.UniqueConstraint("repo_id", "fingerprint", name="uq_evidence_route"),
        sa.CheckConstraint("line > 0", name="ck_evidence_line"),
    )


def downgrade():
    op.drop_table("evidence")
