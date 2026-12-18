import os
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import sqlalchemy as sa

import greenhouse
import lever
from database import JobSource, User
from jobs import store_posting
from test_identity import SignedInCase
from test_jobs import sample
from test_lever import post

URL = "/api/v1/openings"


class OpeningTest(SignedInCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, GREENHOUSE_BOARDS="demo=Example Labs", LEVER_BOARDS="team=Team"))
        self.assertEqual(self.client.get(URL).status_code, 401)
        self.login()

    def sync(self, ids):
        def load(token):
            return dict(meta=dict(total=len(ids)), jobs=[dict(id=i, internal_job_id=i, title="Backend Intern",
                        content="Build APIs", location={"name": "Pune"},
                        absolute_url=f"https://job-boards.greenhouse.io/demo/jobs/{i}") for i in ids])
        with patch("greenhouse.download", side_effect=load):
            self.assertEqual(greenhouse.refresh(self.db, greenhouse.boards()), {"demo": len(ids)})

    def test_search_and_snapshot(self):
        self.sync([1, 2])
        with patch("feeds.read_json", return_value=[post(1)]):
            self.assertEqual(lever.refresh(self.db), {"team": 1})
        result = self.client.get(URL + "?limit=1").json()
        self.assertEqual((result["total"], result["next_cursor"], result["employers"]), (3, 2, ["Example Labs", "Team"]))
        self.assertNotEqual(result["items"], self.client.get(URL + "?limit=1&cursor=2").json()["items"])
        row, = self.client.get(URL + "?employer=Team&provider=lever&role=engi&location=beng").json()["items"]
        self.assertTrue(row["sources"][0]["last_seen"])
        self.assertIn("Python", self.client.get(URL + "/" + row["id"]).json()["description"])
        self.assertNotIn("skill_requirements", row)
        self.assertNotIn("skill_match", row)
        self.assertIn("skill_match", self.client.get(URL + "/" + row["id"]).json())
        skills = self.client.get(URL + "/" + row["id"]).json()["skill_requirements"]
        self.assertIn("python", [s["slug"] for s in skills])
        self.assertEqual(self.client.get(URL + "?employer=Team&provider=greenhouse").json()["total"], 0)
        self.assertEqual(self.client.get(URL + "?provider=other").status_code, 422)
        with patch("greenhouse.download", return_value={}), self.assertLogs("greenhouse"):
            greenhouse.refresh(self.db, greenhouse.boards())
        self.assertEqual(self.client.get(URL).json()["total"], 3)
        self.sync([1])
        self.assertEqual(self.client.get(URL).json()["total"], 2)
        self.sync([])
        self.assertEqual(self.client.get(URL).json()["total"], 1)

    def test_signals_are_filtered_and_compared_to_current_profile(self):
        row = dict(post(1), text="Developer Intern", workplaceType="remote",
                   descriptionPlain="Class of 2027. No experience required.")
        with patch("feeds.read_json", return_value=[row]):
            lever.refresh(self.db)
        self.assertEqual(self.client.get(URL + "?stage=entry").json()["total"], 0)
        self.assertEqual(self.client.get(URL + "?workplace=hybrid").json()["total"], 0)
        self.assertEqual(self.client.get(URL + "?stage=invalid").status_code, 422)
        path = URL + "?workplace=remote&stage=internship&year=2028"
        for year, expected in ((2027, "listed"), (2028, "not_listed")):
            self.db.scalar(sa.select(User)).grad_year = year
            self.db.commit()
            item, = self.client.get(path).json()["items"]
            detail = self.client.get(URL + "/" + item["id"]).json()
            self.assertEqual(item["signals"]["year_check"], expected)
            self.assertEqual(item["signals"], detail["signals"])
            self.assertEqual(item["eligibility"], "unknown")
        with patch("feeds.read_json", return_value=[post(1)]):
            lever.refresh(self.db)
        self.assertEqual(self.client.get(path).json()["total"], 0)
        self.assertEqual(self.client.get(URL).json()["items"][0]["signals"]["years"], [])

    def test_link_identity_staleness_and_privacy(self):
        self.sync([1])
        path = URL + "/" + self.client.get(URL).json()["items"][0]["id"]
        self.assertEqual(self.browser().get(path).status_code, 401)
        source = self.db.scalar(sa.select(JobSource))
        original = source.url
        for bad in [original.replace("demo", "wrong"), original + "?next=bad", original + "2",
                    original.replace(".io/", ".io.example/"), original.replace("https:", "http:")]:
            source.url = bad
            self.db.commit()
            self.assertEqual(self.client.get(path).status_code, 404)
        source.url = original
        with patch.dict(os.environ, GREENHOUSE_BOARDS="demo=Impostor"):
            self.assertEqual(self.client.get(path).status_code, 404)
        source.last_seen = datetime.now(timezone.utc) - timedelta(hours=25)
        owner = self.db.scalar(sa.select(User.id))
        store_posting(self.db, sample(provider="manual", board=None, source_url=original), owner=owner)
        self.db.commit()
        self.assertEqual(self.client.get(URL).json()["total"], 0)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.sync([1])
        self.assertEqual(self.client.get(path).status_code, 200)
