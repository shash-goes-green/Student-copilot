"""Keep the student's decision on the original route citation."""
from alembic import op
import sqlalchemy as sa

revision = "0007_exclusions"
down_revision = "0006_evidence"


def upgrade():
    op.add_column("evidence", sa.Column("excluded", sa.Boolean, nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("evidence", "excluded")
