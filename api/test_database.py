import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from database import Evidence, User, LoginSession, Repository, TargetRole, Role
from main import app


class StorageTest(unittest.TestCase):
    def test_existing_job_skills(self):
        config = Config(str(Path(__file__).with_name("alembic.ini")))
        with sa.create_engine("sqlite://").begin() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            config.attributes["connection"] = conn
            command.upgrade(config, "0010_job_signals")
            conn.execute(sa.text("INSERT INTO jobs (id,title,employer,description,eligibility,status,apply_type) "
                                 "VALUES (:id,'Intern','Demo','Required: JS','{}','open','unknown')"),
                         dict(id=uuid4().hex))
            command.upgrade(config, "head")
            self.assertEqual(conn.exec_driver_sql("SELECT slug, priority FROM skills s JOIN requirements r "
                                                  "ON s.id=r.skill_id").one(), ("javascript", "required"))
            conn.exec_driver_sql("DELETE FROM jobs")
            self.assertEqual(conn.exec_driver_sql("SELECT count(*) FROM requirements").scalar(), 0)

    def test_existing_profiles_survive_role_upgrade(self):
        config = Config(str(Path(__file__).with_name("alembic.ini")))
        with sa.create_engine("sqlite://").begin() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            config.attributes["connection"] = conn
            command.upgrade(config, "0002_repos")
            labels = ["Backend Dev", "Robotics Intern", None]
            ids = [uuid4() for _ in labels]
            for i, label in enumerate(labels):
                conn.execute(sa.insert(User).values(id=ids[i], login=str(i), github_id=i+1, role=label))
            command.upgrade(config, "head")
            self.assertEqual(conn.scalar(sa.select(sa.func.count()).select_from(TargetRole)), 2)
            primary = conn.execute(sa.select(TargetRole.name, TargetRole.priority, Role.name)
                .join(Role).where(TargetRole.user_id == ids[0])).one()
            self.assertEqual(tuple(primary), ("Backend Dev", 1, "Backend Developer"))
            self.assertEqual(conn.scalar(sa.select(TargetRole.name).where(
                TargetRole.role_id.is_(None))), "Robotics Intern")
            command.downgrade(config, "0002_repos")
            self.assertEqual(conn.scalars(sa.select(User.role).order_by(User.github_id)).all(), labels)

    def test_migrate_and_rollback(self):
        config = Config(str(Path(__file__).with_name("alembic.ini")))
        with sa.create_engine("sqlite://").begin() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
            uid = uuid4()
            conn.execute(sa.insert(User).values(id=uid, github_id=5, login="demo"))
            with self.assertRaises(sa.exc.IntegrityError):
                conn.execute(sa.insert(User).values(id=uuid4(), github_id=5, login="duplicate"))
            conn.execute(sa.insert(LoginSession).values(id=uuid4(), user_id=uid,
                         token_hash="sample", expires_at=datetime.now(timezone.utc)))
            self.assertEqual(conn.scalar(sa.select(User.login)), "demo")
            repo = dict(user_id=uid, github_id=9, full_name="demo/sample")
            rid = uuid4()
            conn.execute(sa.insert(Repository).values(id=rid, **repo))
            item = dict(repo_id=rid, fingerprint="1"*64, skill="fastapi", path="app.py",
                        sha="a"*40, line=3, verified_blob="b"*40)
            conn.execute(sa.insert(Evidence).values(id=uuid4(), **item))
            with self.assertRaises(sa.exc.IntegrityError):
                conn.execute(sa.insert(Evidence).values(id=uuid4(), **item))
            with self.assertRaises(sa.exc.IntegrityError):
                conn.execute(sa.insert(Repository).values(id=uuid4(), **repo))
            conn.execute(sa.delete(User))
            self.assertIsNone(conn.scalar(sa.select(Repository.id)))
            self.assertIsNone(conn.scalar(sa.select(Evidence.id)))
            self.assertIsNone(conn.scalar(sa.select(LoginSession.id)))
            command.downgrade(config, "base")
            self.assertFalse(sa.inspect(conn).has_table("users"))
            self.assertFalse(sa.inspect(conn).has_table("sessions"))
            self.assertFalse(sa.inspect(conn).has_table("repos"))
            self.assertFalse(sa.inspect(conn).has_table("tasks"))
            self.assertFalse(sa.inspect(conn).has_table("evidence"))
            self.assertFalse(sa.inspect(conn).has_table("jobs"))
            self.assertFalse(sa.inspect(conn).has_table("sources"))
            command.upgrade(config, "head")
            self.assertTrue(sa.inspect(conn).has_table("jobs"))
            self.assertTrue(sa.inspect(conn).has_table("sources"))
            self.assertTrue(sa.inspect(conn).has_table("tasks"))
            self.assertIn("file_index", [c["name"] for c in sa.inspect(conn).get_columns("repos")])
            self.assertIn("analysis", [c["name"] for c in sa.inspect(conn).get_columns("repos")])
            self.assertTrue(sa.inspect(conn).has_table("sessions"))
            self.assertTrue(sa.inspect(conn).has_table("repos"))

    def test_readiness(self):
        with TestClient(app) as client, patch("database.ready") as check:
            check.return_value = True
            self.assertEqual(client.get("/api/v1/ready").status_code, 200)
            check.return_value = False
            self.assertEqual(client.get("/api/v1/ready").status_code, 503)
            check.side_effect = sa.exc.SQLAlchemyError("private error")
            response = client.get("/api/v1/ready")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private", response.text)
            self.assertEqual(client.get("/api/v1/health").status_code, 200)
