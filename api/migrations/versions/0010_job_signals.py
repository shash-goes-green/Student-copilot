"""Store extracted listing clues separately from personal eligibility."""
from alembic import op
import sqlalchemy as sa

revision = "0010_job_signals"
down_revision = "0009_board_presence"


def upgrade():
    op.add_column("jobs", sa.Column("signals", sa.JSON))


def downgrade():
    op.drop_column("jobs", "signals")
