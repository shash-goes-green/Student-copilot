"""Opt-in integration suite against migrations in an already running Compose stack."""
from sqlalchemy.orm import Session

import database
import test_identity
import test_repositories
import test_sync
import test_ratings
import test_jobs
import test_greenhouse
import test_lever
import test_openings
import test_manual_jobs


class TemporaryTables:
    def setup_database(self):
        # PostgreSQL resolves temporary tables first. Never write test data into
        # a real student's profile, even if the test calls Session.commit().
        engine = database.engine()
        self.addCleanup(engine.dispose)
        connection = self.enterContext(engine.connect())
        connection.begin()
        for name in ("users", "sessions", "repos", "user_target_roles", "tasks", "evidence"):
            connection.exec_driver_sql(
                f"CREATE TEMP TABLE {name} (LIKE public.{name} INCLUDING ALL) ON COMMIT DROP"
            )
        # LIKE does not copy foreign keys. Bind both ends to temporary tables.
        connection.exec_driver_sql("ALTER TABLE pg_temp.evidence ADD FOREIGN KEY (repo_id) "
                                   "REFERENCES pg_temp.repos(id) ON DELETE CASCADE")
        self.db = Session(connection, join_transaction_mode="create_savepoint")


class PostgreSQLIdentityTest(TemporaryTables, test_identity.IdentityTest):
    pass


class PostgreSQLRepositoryTest(TemporaryTables, test_repositories.RepositoryTest):
    pass


class PostgreSQLSyncTest(TemporaryTables, test_sync.SyncTest):
    pass


class PostgreSQLRatingTest(TemporaryTables, test_ratings.RatingTest):
    pass


class TemporaryJobs(TemporaryTables):
    def setup_database(self):
        super().setup_database()
        conn = self.db.connection()
        for name in ("jobs", "sources", "skills", "requirements"):
            conn.exec_driver_sql(f"CREATE TEMP TABLE {name} (LIKE public.{name} INCLUDING ALL) ON COMMIT DROP")
        conn.exec_driver_sql("INSERT INTO pg_temp.skills SELECT * FROM public.skills")
        conn.exec_driver_sql("ALTER TABLE pg_temp.jobs ADD FOREIGN KEY (user_id) "
                             "REFERENCES pg_temp.users(id) ON DELETE CASCADE")
        conn.exec_driver_sql("ALTER TABLE pg_temp.sources ADD FOREIGN KEY (job_id) "
                             "REFERENCES pg_temp.jobs(id) ON DELETE CASCADE")
        conn.exec_driver_sql("ALTER TABLE pg_temp.requirements ADD FOREIGN KEY (job_id) "
                             "REFERENCES pg_temp.jobs(id) ON DELETE CASCADE")
        conn.exec_driver_sql("ALTER TABLE pg_temp.requirements ADD FOREIGN KEY (skill_id) "
                             "REFERENCES pg_temp.skills(id)")


class PostgreSQLJobTest(TemporaryJobs, test_jobs.JobTest):
    pass


class PostgreSQLGreenhouseTest(TemporaryJobs, test_greenhouse.GreenhouseTest):
    pass


class PostgreSQLLeverTest(TemporaryJobs, test_lever.LeverTest):
    pass


class PostgreSQLOpeningTest(TemporaryJobs, test_openings.OpeningTest):
    pass


class PostgreSQLImportTest(TemporaryJobs, test_manual_jobs.ImportTest):
    pass
