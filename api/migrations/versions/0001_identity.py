"""Student profiles and login sessions."""
from alembic import op
import sqlalchemy as sa

revision = "0001_identity"
down_revision = None


def common():
    return [
        sa.Column("id", sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def upgrade():
    if op.get_context().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table("users", *common(),
        sa.Column("github_id", sa.BigInteger, nullable=False, unique=True),
        sa.Column("login", sa.Text, nullable=False),
        sa.Column("degree", sa.Text),
        sa.Column("grad_year", sa.SmallInteger),
        sa.Column("location", sa.Text),
        sa.Column("role", sa.Text),
        sa.Column("encrypted_token", sa.LargeBinary),
        sa.Column("evidence_version", sa.Integer, nullable=False, server_default="0"))
    op.create_table("sessions", *common(),
        sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.Text, nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)))
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])


def downgrade():
    op.drop_table("sessions")
    op.drop_table("users")
    # The database-wide extension may be shared by other schemas.
