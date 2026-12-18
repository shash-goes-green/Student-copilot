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

    def test_single_list_across_locations(self):
        self.sync(range(1, 53))
        with patch("feeds.read_json", return_value=[post(1)]):
            lever.refresh(self.db)
        all_jobs = self.client.get(URL + "?show_all=true").json()
        self.assertEqual((all_jobs["total"], len(all_jobs["items"]), all_jobs["next_cursor"]), (53, 53, None))
        self.assertEqual({row["location"] for row in all_jobs["items"]}, {"Pune", "Bengaluru"})
        pages = [self.client.get(URL + f"?limit=50&cursor={n}").json() for n in (1, 2)]
        self.assertEqual(all_jobs["items"], pages[0]["items"] + pages[1]["items"])
        filtered = self.client.get(URL + "?show_all=true&provider=lever").json()
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["items"][0]["location"], "Bengaluru")
        self.assertEqual(self.browser().get(URL + "?show_all=true").status_code, 401)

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

    def test_rank_before_pagination_and_filter_year(self):
        descriptions = ["Required: Python\nClass of 2027 only", "Required: Python\nClass of 2026 only",
                        "Preferred: SQL\nClass of 2026", "Required: Docker", "Our stack: Python",
                        "Required: Python\nPay a registration fee"]
        posts = [dict(post(i), text=f"Developer {i}", descriptionPlain=description, lists=[])
                 for i, description in enumerate(descriptions, 1)]
        with patch("feeds.read_json", return_value=posts):
            self.assertEqual(lever.refresh(self.db), {"team": 6})
        user = self.db.scalar(sa.select(User))
        user.grad_year = 2027
        self.db.commit()
        ratings = [dict(slug="python", level=1, evidence=[dict(project="private/demo", url="private", test=None)])]
        with patch("matching.summarize", return_value={"ratings": ratings}) as calls:
            first = self.client.get(URL + "?limit=1").json()
            self.assertEqual(calls.call_count, 1)
            self.assertEqual((first["total"], first["ranked_count"], first["next_cursor"]), (5, 2, 2))
            self.assertNotIn("private/demo", str(first))
            top, = first["items"]
            self.assertEqual((top["title"], top["score"], top["eligibility"]), ("Developer 1", 50, "pass"))
            detail = self.client.get(URL + "/" + top["id"]).json()
            self.assertEqual(detail["score"], top["score"])
            second, = self.client.get(URL + "?limit=1&cursor=2").json()["items"]
            self.assertEqual((second["score"], second["eligibility"]), (0, "unknown"))
            self.assertEqual(self.client.get(URL + "?eligibility=unknown&ranked_only=true").json()["total"], 1)
            self.assertEqual(self.client.get(URL + "?sort=newest").json()["total"], 6)
            failed, = self.client.get(URL + "?eligibility=fail").json()["items"]
            self.assertEqual((failed["score"], failed["required_year"]), (None, 2026))
            self.assertEqual(self.client.get(URL + "?eligibility=pass").json()["total"], 1)
            user.grad_year = 2026
            self.db.commit()
            changed, = self.client.get(URL + "?eligibility=pass").json()["items"]
            self.assertEqual(changed["title"], "Developer 2")
        self.assertEqual(self.client.get(URL + "?sort=fake").status_code, 422)
        self.assertEqual(self.client.get(URL + "?eligibility=fake").status_code, 422)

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
