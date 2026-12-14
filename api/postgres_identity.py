"""Opt-in integration suite against migrations in an already running Compose stack."""
from sqlalchemy.orm import Session

import database
import test_identity
import test_repositories


class TemporaryTables:
    def setUp(self):
        super().setUp()
        # PostgreSQL resolves temporary tables first. Never write test data into
        # a real student's profile, even if the test calls Session.commit().
        engine = database.engine()
        self.addCleanup(engine.dispose)
        connection = self.enterContext(engine.connect())
        connection.begin()
        for name in ("users", "sessions", "repos", "user_target_roles", "tasks"):
            connection.exec_driver_sql(
                f"CREATE TEMP TABLE {name} (LIKE public.{name} INCLUDING ALL) ON COMMIT DROP"
            )
        self.db = Session(connection, join_transaction_mode="create_savepoint")
        self.addCleanup(self.db.close)


class PostgreSQLIdentityTest(TemporaryTables, test_identity.IdentityTest):
    pass


class PostgreSQLRepositoryTest(TemporaryTables, test_repositories.RepositoryTest):
    pass
