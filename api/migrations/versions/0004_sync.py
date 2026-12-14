"""Keep the last complete file index and durable sync requests."""
from alembic import op
import sqlalchemy as sa

revision = "0004_sync"
down_revision = "0003_target_roles"


def upgrade():
    op.add_column("repos", sa.Column("file_index", sa.JSON))
    op.create_table("tasks",
        sa.Column("id", sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("key", sa.Text, nullable=False),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("selections", sa.JSON, nullable=False),
        sa.Column("result", sa.JSON),
        sa.Column("error_code", sa.Text),
        sa.UniqueConstraint("user_id", "kind", "key", name="uq_task_key"),
        sa.CheckConstraint("state IN ('queued','running','succeeded','failed')", name="ck_task_state"))
    op.create_index("ix_task_due", "tasks", ["state", "due_at"])


def downgrade():
    op.drop_table("tasks")
    op.drop_column("repos", "file_index")
