import uuid
from unittest.mock import patch

import sqlalchemy as sa

from database import Job, JobSource, Task, User
from test_identity import SignedInCase
from test_jobs import sample
from jobs import store_posting

EXAMPLE = dict(description="Backend Intern\nCompany: Example\nLocation: Pune\nClass of 2027\n"
               "0–1 years of experience\nWork mode: hybrid\nPython required\nPay a registration fee.",
               source_url="https://example.org/jobs/23?utm_source=mail")


class ImportTest(SignedInCase):
    def submit(self, key="one", **fields):
        return self.client.post("/api/v1/jobs", json=EXAMPLE | fields,
                                headers=self.headers | {"Idempotency-Key": key})

    def test_private_roundtrip_and_removal(self):
        self.login()
        self.db.scalar(sa.select(User)).grad_year = 2027
        self.db.commit()
        with patch("httpx.get", side_effect=AssertionError("external request")), \
             patch("httpx.stream", side_effect=AssertionError("external request")):
            saved = self.submit()
        self.assertEqual(saved.status_code, 202)
        result = saved.json()
        self.assertFalse(result["duplicate"])
        task = self.client.get("/api/v1/tasks/" + result["task_id"]).json()
        self.assertEqual(task["state"], "succeeded")
        self.assertEqual(task["result"]["job_id"], result["job_id"])
        self.assertNotIn("registration", str(task))
        path = "/api/v1/imports/" + result["job_id"]
        self.assertEqual(self.client.get(path).json()["skill_requirements"][0]["slug"], "python")
        row, = self.client.get("/api/v1/imports").json()["items"]
        self.assertNotIn("description", row)
        detail = self.client.get(path).json()
        self.assertEqual((detail["title"], detail["employer"], detail["location"]), ("Backend Intern", "Example", "Pune"))
        self.assertEqual(detail["description"], EXAMPLE["description"])
        self.assertEqual(detail["skill_match"]["required"]["items"][0]["state"], "missing_evidence")
        self.assertEqual(detail["signals"]["stage"], "internship")
        self.assertEqual(detail["signals"]["workplace"], "hybrid")
        self.assertEqual(detail["signals"]["year_check"], "listed")
        self.assertIn("payment", detail["signals"]["warnings"])
        self.assertEqual(detail["source_url"], EXAMPLE["source_url"])
        self.assertEqual(self.client.get("/api/v1/openings").json()["total"], 0)
        self.assertEqual(self.client.delete(path).status_code, 403)
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 204)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/tasks/" + result["task_id"]).status_code, 404)
        self.assertIsNone(self.db.scalar(sa.select(JobSource.id)))
        self.assertEqual(self.client.get("/api/v1/imports").json()["items"], [])

    def test_duplicate_checks_and_retries(self):
        self.login()
        saved = self.submit().json()
        self.assertEqual(self.submit().json(), saved)
        self.assertEqual(self.submit(title="Changed").status_code, 409)
        duplicate = self.submit("two", source_url="https://example.org/jobs/23?utm_source=other",
                                description="New description").json()
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(duplicate["job_id"], saved["job_id"])
        self.assertEqual(self.db.scalar(sa.select(Job.description)), EXAMPLE["description"])
        second = self.submit("three", source_url=None, title="Another role", employer="Labs").json()
        self.assertFalse(second["duplicate"])
        same = self.submit("four", source_url=None, title="another ROLE", employer="Labs",
                           description=EXAMPLE["description"].replace(" ", "  ")).json()
        self.assertTrue(same["duplicate"])
        self.assertEqual(self.client.get("/api/v1/imports?limit=1").json()["next_cursor"], 2)
        self.assertEqual(self.client.get("/api/v1/imports?limit=1&cursor=2").json()["total"], 2)

    def test_other_account_cannot_read_delete_or_detect(self):
        self.login()
        public = store_posting(self.db, sample())
        self.db.commit()
        self.assertEqual(self.client.delete("/api/v1/imports/" + str(public.id), headers=self.headers).status_code, 404)
        saved = self.submit().json()
        path = "/api/v1/imports/" + saved["job_id"]
        self.client = self.browser()
        self.assertEqual(self.client.get(path).status_code, 401)
        self.account(98, "other")
        self.login()
        for url in (path, "/api/v1/jobs/" + saved["job_id"], "/api/v1/tasks/" + saved["task_id"]):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/imports").json()["total"], 0)
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 404)
        own = self.submit().json()
        self.assertFalse(own["duplicate"])
        self.assertNotEqual(own["job_id"], saved["job_id"])

    def test_description_only_and_expired_records(self):
        self.login()
        saved = self.client.post("/api/v1/jobs", headers=self.headers,
                                 json={"description": "Graduate Trainee\nFreshers welcome."}).json()
        row = self.client.get("/api/v1/imports/" + saved["job_id"]).json()
        self.assertEqual(row["title"], "Graduate Trainee")
        self.assertEqual(row["signals"]["stage"], "entry")
        self.assertIsNone(row["source_url"])
        expired = self.submit("past", deadline="2020-01-01T00:00:00Z").json()
        self.assertEqual(self.client.get("/api/v1/jobs/" + expired["job_id"]).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/imports/" + expired["job_id"]).status_code, 200)

    def test_reject_unsafe_or_forged_input(self):
        self.login()
        self.assertEqual(self.client.post("/api/v1/jobs", json=EXAMPLE).status_code, 403)
        for fields in (dict(description=" "), dict(description="A"*30001), dict(user_id=str(uuid.uuid4())),
                       dict(source_url="javascript:alert(1)"), dict(source_url="https://user:pass@example.org"),
                       dict(source_url="http://example.org"), dict(source_url="https://localhost/job"),
                       dict(provider="greenhouse"), dict(description="nul\0here")):
            self.assertEqual(self.submit(**fields).status_code, 422)
        self.assertIsNone(self.db.scalar(sa.select(Task.id)))
        self.assertIsNone(self.db.scalar(sa.select(Job.id)))
