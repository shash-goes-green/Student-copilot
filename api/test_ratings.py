import unittest
from uuid import uuid4

import sqlalchemy as sa

from database import Evidence, Repository, User
from ratings import rate
from test_identity import SignedInCase


class RuleTest(unittest.TestCase):
    def test_only_supported_projects_count(self):
        self.assertIsNone(rate(set(), tested={1}, reviewed={1}))
        self.assertEqual(rate({1, 2}, tested={3}, reviewed={3}), (1, "medium"))
        self.assertEqual(rate({1, 2}, tested={1}), (2, "medium"))
        self.assertEqual(rate({1, 2}, tested={1, 2}, reviewed={1}), (3, "high"))
        self.assertEqual(rate({1}, reviewed={1}), (1, "high"))


class RatingTest(SignedInCase):
    def project(self, number, fork=False, skill="fastapi"):
        path = "app/route #1.py"
        repo = Repository(id=uuid4(), user_id=self.owner, full_name=f"student/demo{number}",
                          github_id=number, file_index={path: "b"*40}, head_sha="c"*40,
                          analysis={"fork": fork, "sources": [{"technologies": ["Redis"]}]})
        self.db.add(repo)
        self.db.flush()
        self.db.add(Evidence(id=uuid4(), repo_id=repo.id, fingerprint="f"*64, skill=skill,
                             path=path, sha="a"*40, line=7, verified_blob="b"*40))
        self.db.commit()
        return repo.id

    def sign_in(self):
        self.login()
        self.owner = self.db.scalar(sa.select(User.id).where(User.github_id == 42))

    def test_dependency_only_is_unscored(self):
        self.sign_in()
        self.db.add(Repository(id=uuid4(), user_id=self.owner, github_id=1, full_name="student/demo",
                               analysis={"fork": False, "sources": [
                                   {"kind": "dependency", "technologies": ["FastAPI", "Redis"]}]}))
        self.db.commit()
        self.assertEqual(self.client.get("/api/v1/skills").json(), [])

    def test_private_and_current(self):
        base = "/api/v1/skills"
        evidence = base + "/fastapi/evidence"
        for path in (base, evidence):
            self.assertEqual(self.client.get(path).status_code, 401)
        self.sign_in()
        rid = self.project(1)
        result = self.client.get(base)
        self.assertEqual(result.headers["cache-control"], "no-store")
        rating, = result.json()
        self.assertEqual((rating["slug"], rating["level"], rating["confidence"]), ("fastapi", 1, "medium"))
        self.assertEqual(self.client.get(evidence).json(), rating["evidence"])
        self.assertEqual(rating["evidence"][0]["url"],
                         "https://github.com/student/demo1/blob/" + "a"*40 + "/app/route%20%231.py#L7")
        self.assertEqual(self.client.get(base + "/redis/evidence").json(), [])
        owner, headers = self.client, self.headers
        self.client = self.browser()
        self.account(98, "other")
        self.login()
        for path in (base, evidence):
            self.assertEqual(self.client.get(path + "?user_id=" + str(self.owner)).json(), [])
        self.assertEqual(owner.delete("/api/v1/repos/" + str(rid), headers=headers).status_code, 204)
        self.assertEqual(owner.get(base).json(), [])

    def test_two_tested_projects_and_stale_test_downgrade(self):
        self.sign_in()
        for number in (1, 2):
            repo = self.db.get(Repository, self.project(number))
            repo.file_index = {**repo.file_index, "test_app.py": "d"*40}
            link = dict(app="app/route #1.py", app_blob="b"*40, path="test_app.py",
                        blob="d"*40, sha="e"*40, line=5)
            repo.analysis = {**repo.analysis, "_test_links": {"f"*64: link}}
            self.db.commit()
            rating, = self.client.get("/api/v1/skills").json()
            self.assertEqual((rating["level"], rating["confidence"]), (number + 1, "medium"))
        repo.file_index = {**repo.file_index, "test_app.py": "0"*40}
        self.db.commit()
        self.assertEqual(self.client.get("/api/v1/skills").json()[0]["level"], 2)

    def test_exclude_restore_and_replay(self):
        self.sign_in()
        self.project(1)
        base = "/api/v1/skills"
        original = self.client.get(base).json()
        item, = original[0]["evidence"]
        url = "/api/v1/evidence/" + item["id"]
        for value, version in [(True, 1), (True, 1), (False, 2)]:
            response = self.client.patch(url, headers=self.headers, json={"excluded": value})
            self.assertEqual(response.json(), {"id": item["id"], "excluded": value})
            self.assertEqual(self.db.scalar(sa.select(User.evidence_version).where(User.id == self.owner)), version)
            expected = [] if value else original
            self.assertEqual(self.client.get(base).json(), expected)
            self.assertEqual(self.client.get(base + "/review").json(),
                             dict(ratings=expected, excluded=[dict(item, excluded=True)] if value else []))
            self.assertEqual(self.client.get(base + "/fastapi/evidence").json(), [dict(item, excluded=value)])

    def test_private_decisions(self):
        self.sign_in()
        self.project(1)
        review = "/api/v1/skills/review"
        original = self.client.get(review).json()
        url = "/api/v1/evidence/" + original["ratings"][0]["evidence"][0]["id"]
        body = {"excluded": True}
        self.assertEqual(self.client.patch(url, json=body).status_code, 403)
        for invalid in [{}, {"excluded": "false"}, dict(body, user_id=str(self.owner))]:
            self.assertEqual(self.client.patch(url, headers=self.headers, json=invalid).status_code, 422)
        owner = self.client
        self.client = self.browser()
        self.assertEqual(self.client.get(review).status_code, 401)
        self.assertEqual(self.client.patch(url, json=body).status_code, 401)
        self.account(98, "other")
        self.login()
        self.assertEqual(self.client.patch(url, headers=self.headers, json=body).status_code, 404)
        self.assertEqual(self.client.get(review).json(), dict(ratings=[], excluded=[]))
        self.assertEqual(owner.get(review).json(), original)

    def test_related_requires_active_evidence_in_the_same_project(self):
        self.sign_in()
        rid = self.project(1)
        self.project(2, skill="flask")
        base = "/api/v1/skills"

        def edges():
            return {r["slug"]: r["related"] for r in self.client.get(base).json()}

        separate = {"fastapi": [], "flask": []}
        connected = {"fastapi": ["flask"], "flask": ["fastapi"]}
        self.assertEqual(edges(), separate)
        repo = self.db.get(Repository, rid)
        repo.file_index = {**repo.file_index, "other.py": "d"*40}
        for line in (4, 7):
            self.db.add(Evidence(id=uuid4(), repo_id=rid, fingerprint=str(line)*64, skill="flask",
                                 path="other.py", sha="e"*40, line=line, verified_blob="d"*40))
        self.db.commit()
        self.assertEqual(edges(), connected)
        items = self.client.get(base + "/flask/evidence").json()
        shared = [item for item in items if item["repo_id"] == str(rid)]
        self.assertEqual(len(shared), 2)
        for item, expected in zip(shared, [connected, separate]):
            url = "/api/v1/evidence/" + item["id"]
            self.assertEqual(self.client.patch(url, headers=self.headers, json={"excluded": True}).status_code, 200)
            self.assertEqual(edges(), expected)
        self.client.patch(url, headers=self.headers, json={"excluded": False})
        self.assertEqual(edges(), connected)
        repo.file_index = {**repo.file_index, "other.py": "0"*40}
        self.db.commit()
        self.assertEqual(edges(), separate)

    def test_multiple_projects_do_not_imply_tests(self):
        self.sign_in()
        self.project(1)
        self.project(2)
        self.project(3, fork=True)
        self.project(4, fork=None)
        stale = self.project(5, skill="flask")
        self.db.get(Repository, stale).file_index = {}
        self.db.commit()
        rating, = self.client.get("/api/v1/skills").json()
        self.assertEqual(rating["level"], 1)
        self.assertEqual(len(rating["evidence"]), 2)
        self.assertIn("2 projects", rating["rationale"])
