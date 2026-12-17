import os
import unittest
from contextlib import nullcontext
from unittest.mock import patch

import httpx
import sqlalchemy as sa

import greenhouse
from database import Job, JobSource
from test_identity import SignedInCase


def feed(*ids):
    jobs = [dict(id=i, internal_job_id=100, title=f"Developer {i}", location={"name": " Pune "},
                 absolute_url=f"https://example.org/jobs/{i}",
                 content="&lt;p&gt;Build APIs&lt;/p&gt;&lt;script&gt;hidden&lt;/script&gt;"
                         "&lt;li&gt;Python &amp;amp; SQL&lt;/li&gt;") for i in ids]
    return dict(jobs=jobs, meta=dict(total=len(ids)))


class GreenhouseTest(SignedInCase):
    def setUp(self):
        super().setUp()
        self.login()
        self.config = {"demo": "Example"}
        self.fetch = self.enterContext(patch("greenhouse.download"))

    def sync(self, data):
        self.fetch.return_value = data
        return greenhouse.refresh(self.db, self.config)["demo"]

    def test_live_shape_to_authenticated_api(self):
        data = feed(1, 2, 3)
        data["jobs"][2]["internal_job_id"] = None
        self.assertEqual(self.sync(data), 2)
        self.assertEqual(self.sync(data), 2)
        rows = self.client.get("/api/v1/jobs?location=pune").json()["items"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(self.db.scalar(sa.select(sa.func.count()).select_from(JobSource)), 2)
        for row in rows:
            self.assertEqual((row["employer"], row["revision"]), ("Example", 1))
            self.assertEqual(row["sources"][0]["provider"], "greenhouse")
            detail = self.client.get("/api/v1/jobs/" + row["id"]).json()
            self.assertEqual(detail["description"], "Build APIs\nPython & SQL")
        data["jobs"][0]["title"] = "Updated"
        self.assertEqual(self.sync(data), 2)
        self.assertEqual(self.db.scalar(sa.select(Job.revision).where(Job.title == "Updated")), 2)

    def test_failed_empty_and_incomplete_refreshes_preserve_records(self):
        self.assertEqual(self.sync(feed(1)), 1)
        malformed = feed(2, 3)
        malformed["jobs"][1]["absolute_url"] = "javascript:bad"
        with self.assertLogs("greenhouse", "WARNING") as logs:
            for bad in (malformed, feed(2, 2), {"jobs": [], "meta": {"total": 5}}, {}):
                self.assertIsNone(self.sync(bad))
        self.assertNotIn("javascript", str(logs.output))
        self.assertEqual(self.sync(feed()), 0)
        self.fetch.side_effect = [httpx.ReadTimeout("timeout"), feed(4)]
        with self.assertLogs("greenhouse", "WARNING"):
            result = greenhouse.refresh(self.db, {"demo": "Example", "next": "Next"})
        self.assertEqual(result, {"demo": None, "next": 1})
        self.assertEqual(set(self.db.scalars(sa.select(Job.title))), {"Developer 1", "Developer 4"})

    def test_mid_batch_rollback(self):
        self.sync(feed(1))
        changed = feed(1, 2)
        changed["jobs"][0]["title"] = "Discard me"
        store = greenhouse.store_posting

        def fail_second(db, item):
            if item.external_id == "2":
                raise sa.exc.SQLAlchemyError("abort")
            return store(db, item)

        with patch("greenhouse.store_posting", side_effect=fail_second), self.assertLogs("greenhouse", "WARNING"):
            self.assertIsNone(self.sync(changed))
        self.assertEqual(self.db.scalars(sa.select(Job.title)).all(), ["Developer 1"])


class FetchTest(unittest.TestCase):
    def test_only_configured_tokens_and_bounded_responses(self):
        with patch.dict(os.environ, GREENHOUSE_BOARDS=" Demo=Example ; second=Team "):
            self.assertEqual(greenhouse.boards(), {"demo": "Example", "second": "Team"})
        for bad in ("../path=bad", "demo=one;DEMO=two", "https://example.org=Example", "demo="):
            with patch.dict(os.environ, GREENHOUSE_BOARDS=bad), self.assertRaises(ValueError):
                greenhouse.boards()
        url = "https://boards-api.greenhouse.io/v1/boards/demo/jobs"
        with patch("greenhouse.httpx.stream") as stream:
            with self.assertRaises(ValueError):
                greenhouse.download("../../bad")
            stream.assert_not_called()
            for status, error in [(302, httpx.HTTPStatusError), (429, httpx.HTTPStatusError), (200, ValueError)]:
                stream.return_value = nullcontext(httpx.Response(status, request=httpx.Request("GET", url),
                                                                 content=b"{}"))
                with patch("greenhouse.MAX_BYTES", 1), self.assertRaises(error):
                    greenhouse.download("demo")
            self.assertEqual(stream.call_args.args, ("GET", url))
            self.assertFalse(stream.call_args.kwargs["follow_redirects"])
            self.assertEqual(stream.call_args.kwargs["params"], {"content": "true"})
