import os
from unittest.mock import patch
from uuid import UUID

import httpx
import sqlalchemy as sa

import lever
from database import Job
from test_identity import SignedInCase


def post(number):
    key = str(UUID(int=number))
    return dict(id=key, text="Engineer", hostedUrl=f"https://jobs.lever.co/team/{key}",
                categories={"location": " Bengaluru ", "commitment": "Internship"},
                descriptionPlain="", lists=[dict(text="Skills", content="<li>Python</li><li>SQL</li>")])


class LeverTest(SignedInCase):
    def setUp(self):
        super().setUp()
        self.login()
        self.enterContext(patch.dict(os.environ, LEVER_BOARDS="team=Example"))
        self.fetch = self.enterContext(patch("feeds.read_json"))
        self.enterContext(patch("lever.PAGE", 2))

    def test_pages_repeat_and_update(self):
        self.fetch.side_effect = [[post(1), post(2)], [post(3)]] * 2
        for _ in range(2):
            self.assertEqual(lever.refresh(self.db), {"team": 3})
        self.assertEqual(self.fetch.call_args.args, ("https://api.lever.co/v0/postings/team",
                                                   {"mode": "json", "skip": 2, "limit": 2}))
        rows = self.client.get("/api/v1/jobs?location=bengaluru").json()["items"]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["revision"] == 1 for row in rows))
        detail = self.client.get("/api/v1/jobs/" + rows[0]["id"]).json()
        self.assertEqual(detail["employment_type"], "Internship")
        self.assertEqual(detail["description"], "Skills\n\nPython\nSQL")
        self.fetch.side_effect = [[dict(post(1), text="Updated", descriptionPlain="Build APIs")]]
        self.assertEqual(lever.refresh(self.db), {"team": 1})
        self.assertEqual(self.db.scalar(sa.select(Job.revision).where(Job.title == "Updated")), 2)

    def test_bad_second_page_preserves_first_snapshot(self):
        self.fetch.return_value = [post(1)]
        lever.refresh(self.db)
        for error in [httpx.ReadTimeout("timeout"), [post(2)], {},
                      [dict(post(3), hostedUrl="https://example.org/fake")]]:
            self.fetch.side_effect = [[dict(post(1), text="Changed"), post(2)], error]
            with self.assertLogs("lever", "WARNING"):
                self.assertEqual(lever.refresh(self.db), {"team": None})
            self.assertEqual(self.db.scalars(sa.select(Job.title)).all(), ["Engineer"])
