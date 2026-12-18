from datetime import datetime, timezone
from uuid import uuid4

import sqlalchemy as sa
from pydantic import ValidationError

from database import Job, JobSource, User, Repository, Evidence
from jobs import Posting, store_posting
from test_identity import SignedInCase

URL = "/api/v1/jobs"


def sample(**changes):
    return Posting(**(dict(provider="greenhouse", board="Demo", external_id="42",
                           title=" Backend  Intern ", employer=" Example   Labs ", location=" Pune ",
                           source_url="https://example.org/jobs/42", description="Build APIs") | changes))


class JobTest(SignedInCase):
    def setUp(self):
        super().setUp()
        self.login()
        self.owner = self.db.scalar(sa.select(User.id).where(User.github_id == 42))

    def save(self, owner=None, **changes):
        job = store_posting(self.db, sample(**changes), owner=owner)
        self.db.commit()
        return str(job.id)

    def test_personal_coverage_on_shared_job(self):
        path = URL + "/" + self.save(description="Required: FastAPI, FastAPI\nPreferred: Flask\nStack: Docker")
        repo = Repository(id=uuid4(), user_id=self.owner, full_name="student/private-check",
                          github_id=777, file_index={"main.py": "b"*40}, head_sha="c"*40,
                          analysis={"fork": False})
        self.db.add(repo)
        self.db.flush()
        row = Evidence(id=uuid4(), repo_id=repo.id, fingerprint="d"*64, skill="fastapi",
                       path="main.py", sha="a"*40, line=7, verified_blob="b"*40)
        self.db.add(row)
        self.db.commit()
        response = self.client.get(path)
        self.assertEqual(response.headers["cache-control"], "no-store")
        match = response.json()["skill_match"]
        self.assertEqual(match["required"]["coverage"], 0.5)
        item, = match["required"]["items"]
        self.assertIn("student/private-check", item["citation"]["url"])
        self.assertEqual(match["preferred"]["coverage"], 0)
        self.assertEqual(response.json()["score"], 35)
        self.assertEqual(self.client.get(URL + "?sort=match").json()["items"][0]["score"], 35)
        url = "/api/v1/evidence/" + str(row.id)
        for excluded in (True, False):
            self.assertEqual(self.client.patch(url, headers=self.headers, json={"excluded": excluded}).status_code, 200)
            current = self.client.get(path).json()["skill_match"]["required"]
            self.assertEqual(current["coverage"], 0 if excluded else 0.5)
        self.client = self.browser()
        self.account(98, "other")
        self.login()
        other = self.client.get(path + "?user_id=" + str(self.owner))
        self.assertNotIn("private-check", other.text)
        self.assertEqual(other.json()["score"], 0)
        self.assertEqual(other.json()["skill_match"]["required"]["coverage"], 0)

    def test_skill_refresh(self):
        first = self.save(description="Required: JS, SQL")
        self.assertEqual(first, self.save(description="Required: JS, SQL"))
        def read():
            return self.client.get(URL + "/" + first).json()["skill_requirements"]
        self.assertEqual([r["slug"] for r in read()], ["javascript", "sql"])
        self.save(description="Postgres preferred")
        self.assertEqual(read(), [dict(slug="postgresql", name="PostgreSQL", category="Databases",
                                      priority="preferred", original_text="Postgres preferred",
                                      source="description", line=1)])
        self.save()
        self.assertEqual(read(), [])

    def test_repeat_refresh_and_board_identity(self):
        first = self.save(deadline="2099-03-01T05:30:00+05:30")
        self.assertEqual(first, self.save(board="demo", title="Backend Intern", deadline="2099-03-01T00:00:00Z"))
        read = self.client.get(URL + "/" + first).json()
        self.assertEqual((read["employer"], read["title"], read["location"], read["revision"]),
                         ("Example Labs", "Backend Intern", "Pune", 1))
        deadline = datetime.fromisoformat(read["deadline"])
        self.assertEqual(deadline, datetime(2099, 3, 1, tzinfo=timezone.utc))
        self.assertEqual(deadline.tzinfo, timezone.utc)
        self.assertEqual((read["score"], read["eligibility"]), (None, "unknown"))
        self.assertEqual(first, self.save(description="Updated"))
        read = self.client.get(URL + "/" + first).json()
        self.assertEqual((read["description"], read["revision"], read["deadline"]), ("Updated", 2, None))
        self.assertEqual(len({first, self.save(board="other"), self.save(provider="lever")}), 3)
        self.assertEqual(self.db.scalar(sa.select(sa.func.count()).select_from(JobSource)), 3)

    def test_public_aliases_before_pagination_and_private_isolation(self):
        first = self.save()
        second = self.save(provider="lever", title="backend intern", description="Build   APIs",
                           source_url="https://example.org/lever/42")
        page = self.client.get(URL + "?limit=1").json()
        self.assertIsNone(page["next_cursor"])
        item, = page["items"]
        self.assertFalse(item["possible_duplicate"])
        self.assertEqual({s["provider"] for s in item["sources"]}, {"greenhouse", "lever"})
        for key in (first, second):
            self.assertEqual(len(self.client.get(URL + "/" + key).json()["sources"]), 2)
        private = self.save(owner=self.owner, provider="manual", board=None)
        rows = self.client.get(URL).json()["items"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(next(r for r in rows if r["id"] == private)["sources"]), 1)
        self.save(provider="lever", description="Different duties")
        rows = self.client.get(URL).json()["items"]
        self.assertEqual({r["id"] for r in rows if r["possible_duplicate"]}, {first, second})
        self.save(provider="lever", status="closed")
        rows = self.client.get(URL).json()["items"]
        self.assertEqual({r["id"] for r in rows}, {first, private})
        self.assertTrue(all(len(r["sources"]) == 1 and not r["possible_duplicate"] for r in rows))

    def test_multiple_requisitions_are_not_collapsed(self):
        self.save()
        self.save(external_id="43")
        self.save(provider="lever")
        rows = self.client.get(URL).json()["items"]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["possible_duplicate"] for r in rows))

    def test_active_only_and_pagination(self):
        closed = self.save(status="closed")
        expired = self.save(external_id="2", deadline="2000-01-01T00:00:00Z")
        for key in (closed, expired):
            self.assertEqual(self.client.get(URL + "/" + key).status_code, 404)
        self.assertEqual(self.client.get(URL).json()["items"], [])
        self.assertEqual(self.save(), closed)
        other = self.save(external_id="3", location="Delhi")
        page = self.client.get(URL + "?limit=1").json()
        last = self.client.get(URL + "?limit=1&cursor=2").json()
        self.assertEqual((page["next_cursor"], last["next_cursor"]), (2, None))
        self.assertEqual({p["items"][0]["id"] for p in (page, last)}, {closed, other})
        self.assertEqual(self.client.get(URL + "?role=INTERN&location=pune").json()["items"][0]["id"], closed)
        self.assertEqual(self.client.get(URL + "?role=%25").json()["items"], [])
        self.assertEqual(self.client.get(URL + "?limit=101").status_code, 422)

    def test_manual_isolation_and_deletion(self):
        shared = self.save()
        manual = dict(provider="manual", board=None, source_url=None, description="Private draft")
        mine = self.save(owner=self.owner, **manual)
        result = self.client.get(URL + "/" + mine)
        self.assertEqual(result.json()["apply_type"], "unknown")
        self.assertEqual(result.headers["cache-control"], "no-store")
        self.client = self.browser()
        for path in (URL, URL + "/" + mine):
            self.assertEqual(self.client.get(path).status_code, 401)
        self.account(98, "other")
        self.login()
        other = self.db.scalar(sa.select(User.id).where(User.github_id == 98))
        theirs = self.save(owner=other, **manual)
        self.assertNotEqual(mine, theirs)
        self.assertEqual(self.client.get(URL + "/" + mine).status_code, 404)
        rows = self.client.get(URL + "?user_id=" + str(self.owner)).json()["items"]
        self.assertEqual({row["id"] for row in rows}, {shared, theirs})
        self.assertNotIn("external_key", str(rows))
        self.db.execute(sa.delete(User).where(User.id == self.owner))
        self.db.commit()
        for table in (Job, JobSource):
            self.assertEqual(self.db.scalar(sa.select(sa.func.count()).select_from(table)), 2)

    def test_invalid_snapshots_do_not_close_a_job(self):
        key = self.save()
        for changes in (dict(title=" "), dict(source_url="javascript:alert(1)"),
                        dict(source_url="https://user:pass@example.org"), dict(deadline="2030-01-01T10:30:00"),
                        dict(user_id=str(uuid4())), dict(provider="unsupported")):
            with self.assertRaises(ValidationError):
                sample(**changes)
        with self.assertRaises(ValueError):
            store_posting(self.db, sample(provider="manual", board=None))
        with self.assertRaises(ValueError):
            store_posting(self.db, sample(), owner=self.owner)
        self.assertEqual(self.client.get(URL + "/" + key).json()["revision"], 1)
