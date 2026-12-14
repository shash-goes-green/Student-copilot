"""Rank student career preferences and keep custom titles private."""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "0003_target_roles"
down_revision = "0002_repos"

CATALOG = {
    "Backend Developer": ["Backend Dev", "Backend Engineer", "Back-end Developer"],
    "Frontend Developer": ["Frontend Dev", "Frontend Engineer", "Front-end Developer"],
    "Full Stack Developer": ["Fullstack Developer", "Full Stack Engineer", "Full-stack Developer"],
    "AI/ML Engineer": ["AI Engineer", "ML Engineer", "Machine Learning Engineer"],
    "Data Engineer": [],
    "Data Analyst": [],
    "Data Scientist": [],
    "DevOps Engineer": ["DevOps"],
    "Cloud Engineer": [],
    "Mobile Developer": ["Mobile App Developer"],
    "QA Engineer": ["Software Tester"],
    "Software Engineer": ["Software Developer"],
    "Cybersecurity Analyst": [],
    "Product Designer": [],
    "Product Manager": [],
}


def common():
    return [
        sa.Column("id", sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def upgrade():
    roles = op.create_table("roles", *common(),
        sa.Column("name", sa.Text, nullable=False, unique=True),
        sa.Column("aliases", sa.JSON, nullable=False))
    targets = op.create_table("user_target_roles", *common(),
        sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_id", sa.Uuid, sa.ForeignKey("roles.id")),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("name_key", sa.Text, nullable=False),
        sa.Column("priority", sa.SmallInteger, nullable=False),
        sa.UniqueConstraint("user_id", "priority", name="uq_target_priority"),
        sa.UniqueConstraint("user_id", "name_key", name="uq_target_name"),
        sa.CheckConstraint("priority BETWEEN 1 AND 5", name="ck_target_priority"))
    conn = op.get_bind()
    lookup = {}
    for name, aliases in CATALOG.items():
        role_id = uuid4()
        conn.execute(roles.insert().values(id=role_id, name=name, aliases=aliases))
        for label in [name, *aliases]:
            lookup[label.casefold()] = (role_id, name.casefold())
    users = sa.table("users", sa.column("id", sa.Uuid), sa.column("role", sa.Text))
    for uid, title in conn.execute(sa.select(users.c.id, users.c.role).where(users.c.role.is_not(None))):
        key = " ".join(title.split()).casefold()
        if key:
            role_id, name_key = lookup.get(key, (None, key))
            conn.execute(targets.insert().values(id=uuid4(), user_id=uid, priority=1,
                name=title, name_key=name_key, role_id=role_id))


def downgrade():
    # users.role still holds the primary title for the single-role application.
    op.drop_table("user_target_roles")
    op.drop_table("roles")
