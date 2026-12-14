"""Derived, project-level findings for the last successful sync."""
from alembic import op
import sqlalchemy as sa

revision = "0005_analysis"
down_revision = "0004_sync"


def upgrade():
    op.add_column("repos", sa.Column("analysis", sa.JSON))


def downgrade():
    op.drop_column("repos", "analysis")
