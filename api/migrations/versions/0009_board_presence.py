"""Require a fresh board snapshot before surfacing an opening."""
from alembic import op
import sqlalchemy as sa

revision = "0009_board_presence"
down_revision = "0008_jobs"


def upgrade():
    op.add_column("sources", sa.Column("listed", sa.Boolean, nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("sources", "listed")
