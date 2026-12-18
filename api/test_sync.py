"""Exercise repository sync without external GitHub requests."""
import hashlib
from unittest.mock import patch

import httpx
import sqlalchemy as sa
from fastapi import HTTPException

from database import Evidence, Repository
from sync import describe_change, process_next
from test_identity import SignedInCase
from test_repositories import SAMPLE


def snapshot(head, files, truncated=False):
    commits = [{"sha": head*40, "commit": {"tree": {"sha": "f"*40}}}]
    tree = {"sha": "f"*40, "truncated": truncated, "tree": [
        {"path": path, "type": "blob", "sha": value*40} for path, value in files.items()
    ]}
    return [(SAMPLE, False), (commits, False), (tree, False)]


class SyncTest(SignedInCase):
    def setUp(self):
        super().setUp()
        self.login()
        with patch("repositories.httpx.get", return_value=httpx.Response(200, json=SAMPLE,
                   request=httpx.Request("GET", "https://api.github.com/repos/student/demo"))):
            self.repo = self.client.put("/api/v1/repos/15", headers=self.headers, json={"name": "demo"}).json()

    def submit(self, key="first", ids=None):
        return self.client.post("/api/v1/sync", headers=self.headers | {"Idempotency-Key": key},
                                json={"github_ids": [15] if ids is None else ids})

    def run_job(self, responses, key="first"):
        request = self.submit(key)
        self.assertEqual(request.status_code, 202)
        status = "/api/v1/tasks/" + request.json()["task_id"]
        self.assertEqual(self.client.get(status).json()["state"], "queued")
        with patch("sync.github", side_effect=responses) as fetch:
            self.assertTrue(process_next(self.db))
            self.assertEqual(fetch.call_count, len(responses))
        return self.client.get(status).json()

    def sync_passport(self, files, authors):
        """Supply GitHub responses while exercising real blob checks and attribution."""
        from contextlib import nullcontext

        replies = snapshot("a", {})
        blobs = {}
        for path, body in files.items():
            digest = hashlib.sha1(f"blob {len(body)}\0".encode() + body, usedforsecurity=False).hexdigest()
            blobs[digest] = body
            replies[2][0]["tree"].append(dict(path=path, type="blob", sha=digest, size=len(body)))

        def github(user, url, **params):
            if "path" in params:
                sha, author = authors[params["path"]]
                return [dict(sha=sha*40, parents=[], author=dict(type="User", id=author))], False
            return replies.pop(0)

        def stream(method, url, **kwargs):
            body = blobs[url.rsplit("/", 1)[1]]
            return nullcontext(httpx.Response(200, stream=httpx.ByteStream(body), request=httpx.Request(method, url)))

        task = self.submit().json()["task_id"]
        with patch("sync.github", side_effect=github), patch("analysis.httpx.stream", side_effect=stream):
            self.assertTrue(process_next(self.db))
        self.assertEqual(self.client.get("/api/v1/tasks/" + task).json()["state"], "succeeded")
        return self.client.get("/api/v1/repos?selected=true").json()["items"][0]["analysis"]

    def test_passport_team_project(self):
        report = self.sync_passport({
            "main.py": b"from fastapi import FastAPI\napp = FastAPI()\n@app.get('/me')\ndef me(): return 1",
            "peer.py": b"import flask, redis\napp = flask.Flask(__name__)\n@app.get('/')\ndef home(): return 'ok'",
            "requirements.txt": b"redis\nflask\nfastapi",
        }, {"main.py": ("b", 42), "peer.py": ("c", 77)})
        self.assertEqual({row["status"] for row in report["file_history"]}, {"self", "other"})
        self.assertIn("Redis", report["sources"][0]["technologies"])
        review = "/api/v1/skills/review"
        passport = self.client.get(review).json()
        rating, = passport["ratings"]
        self.assertEqual((rating["slug"], rating["level"], rating["related"]), ("fastapi", 1, []))
        item, = rating["evidence"]
        self.assertEqual(item["url"], "https://github.com/student/demo/blob/" + "b"*40 + "/main.py#L3")
        url = "/api/v1/evidence/" + item["id"]
        for excluded in (True, False):
            self.assertEqual(self.client.patch(url, headers=self.headers, json={"excluded": excluded}).status_code, 200)
            updated = self.client.get(review).json()
            self.assertEqual(updated["ratings"], [] if excluded else [rating])
        self.assertEqual(self.client.delete("/api/v1/repos/" + str(self.repo["id"]), headers=self.headers).status_code, 204)
        self.assertEqual(self.client.get(review).json(), {"ratings": [], "excluded": []})

    def test_passport_manifest_only(self):
        report = self.sync_passport({"requirements.txt": b"fastapi\nflask\nredis"}, {})
        self.assertEqual(report["sources"][0]["technologies"], ["FastAPI", "Flask", "Redis"])
        self.assertEqual(self.client.get("/api/v1/skills/review").json(), {"ratings": [], "excluded": []})

    def test_first_repeat_and_changes(self):
        initial = snapshot("a", {"app.py": "1", "old.txt": "2", ".env": "3", "node_modules/x": "4"})
        first = self.run_job(initial)
        self.assertEqual(first["state"], "succeeded")
        self.assertEqual(first["result"][0]["added"], 2)
        same = self.run_job(initial[:2], "repeat")
        self.assertEqual(same["result"][0]["modified"], 0)
        updated = self.run_job(snapshot("b", {"app.py": "3", "new.py": "4"}), "changed")
        result = updated["result"][0]
        self.assertEqual([result[k] for k in ("added", "modified", "removed")], [1, 1, 1])
        self.assertEqual(self.db.scalar(sa.select(Repository.file_index)),
                         {"app.py": "3"*40, "new.py": "4"*40})
        self.assertFalse(process_next(self.db))

    def test_phase_two_sync_repeat_delete_and_disconnect(self):
        """Only the GitHub HTTP boundary is simulated during sync."""
        root = "https://api.github.com/repos/student/demo"
        body = b"import pandas  # discarded after analysis\n"
        digest = hashlib.sha1(f"blob {len(body)}\0".encode() + body, usedforsecurity=False).hexdigest()
        source = dict(path="stats.py", type="blob", sha=digest, size=len(body))
        keep = dict(path="index.ts", type="blob", sha="3"*40, size=10)
        ignored = dict(path=".env", type="blob", sha="4"*40, size=10)
        revisions = {"a": [source, keep, ignored], "b": [keep, ignored]}
        head = "a"
        trees = []
        history = []

        def metadata(url, *, params, headers, **options):
            self.assertNotIn("Authorization", headers)
            tree_id = ("1" if head == "a" else "2") * 40
            if url == root:
                data = SAMPLE
            elif url == root + "/commits" and "path" in params:
                self.assertEqual(params, {"sha": head*40, "path": "stats.py", "per_page": 1})
                history.append(head)
                data = [{"sha": "d"*40, "parents": [], "author": {"type": "User", "id": 42,
                         "login": "private_marker"}, "commit": {"message": "private_marker"}}]
            elif url == root + "/commits":
                self.assertEqual(params, {"per_page": 1})
                data = [{"sha": head*40, "commit": {"tree": {"sha": tree_id}}}]
            else:
                self.assertEqual(url, root + "/git/trees/" + tree_id)
                self.assertEqual(params, {"recursive": "1"})
                trees.append(head)
                data = dict(sha=tree_id, truncated=False, tree=revisions[head])
            return httpx.Response(200, json=data, request=httpx.Request("GET", url))

        def sync_and_read(key):
            response = self.submit(key)
            self.assertEqual(response.status_code, 202)
            self.assertTrue(process_next(self.db))
            task = self.client.get("/api/v1/tasks/" + response.json()["task_id"]).json()
            self.assertEqual(task["state"], "succeeded")
            self.assertNotIn("stats.py", str(task))
            saved = self.client.get("/api/v1/repos?selected=true").json()["items"]
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["head_sha"], head*40)
            self.assertNotIn("discarded after analysis", str(saved))
            return task["result"][0], saved[0]["analysis"]

        with patch("repositories.httpx.get", side_effect=metadata), patch("analysis.httpx.stream") as stream:
            url = root + "/git/blobs/" + digest
            stream.return_value.__enter__.return_value = httpx.Response(
                200, stream=httpx.ByteStream(body), request=httpx.Request("GET", url))
            first, baseline = sync_and_read("baseline")
            self.assertEqual(baseline["file_history"], [
                dict(path="stats.py", status="self", sha="d"*40, change=dict(
                    kind="no_signal", added=0, removed=0, calls_delta=0, flow_delta=0, evidence=[]))])
            self.assertNotIn("private_marker", str(baseline))
            self.assertEqual(first["files"], 2)
            self.assertEqual(baseline["sources"], [
                dict(path="stats.py", kind="import", technologies=["pandas"], sha=digest)])
            repeat, unchanged = sync_and_read("repeat")
            self.assertEqual(unchanged, baseline)
            self.assertEqual([repeat[k] for k in ("added", "modified", "removed")], [0, 0, 0])
            head = "b"
            final, report = sync_and_read("deleted")
            self.assertEqual(trees, ["a", "b"])
            self.assertEqual(history, ["a"])
            self.assertEqual(report["file_history"], [])
            stream.assert_called_once()
            self.assertEqual(stream.call_args.args, ("GET", url))
            self.assertEqual(final["removed"], 1)
            self.assertEqual(report["sources"], [])
            self.assertEqual(report["languages"], {"TypeScript": 1})
            self.assertEqual(report["comparison"], dict(previous_sha="a"*40, changes=[
                dict(path="stats.py", status="path_removed", technologies=["pandas"])]))
            self.assertEqual(self.db.scalar(sa.select(Repository.file_index)), {"index.ts": "3"*40})

        removed = self.client.delete("/api/v1/repos/" + self.repo["id"], headers=self.headers)
        self.assertEqual(removed.status_code, 204)
        self.assertEqual(self.client.get("/api/v1/repos?selected=true").json()["items"], [])
        self.assertIsNone(self.db.scalar(sa.select(Repository)))

    def test_batch_failure_leaves_both_projects_at_the_previous_revision(self):
        other = SAMPLE | {"id": 16, "full_name": "student/other"}
        with patch("repositories.github", return_value=(other, False)):
            response = self.client.put("/api/v1/repos/16", headers=self.headers, json={"name": "other"})
            self.assertEqual(response.status_code, 200)

        def batch(head, fail_second=False):
            response = self.submit(head, [15, 16])
            self.assertEqual(response.status_code, 202)
            # Row order can differ across databases. Fail the second tree in either order.
            seen = []

            def fetch(user, path, **params):
                name = path.split("/")[3]
                if path.endswith("/commits"):
                    return snapshot(head, {})[1]
                if "/git/trees/" in path:
                    seen.append(name)
                    return snapshot(head, {name + ".py": head}, fail_second and len(seen) == 2)[2]
                return (SAMPLE if name == "demo" else other), False

            with patch("sync.github", side_effect=fetch):
                self.assertTrue(process_next(self.db))
            self.assertCountEqual(seen, ["demo", "other"])
            status = self.client.get("/api/v1/tasks/" + response.json()["task_id"]).json()
            saved = self.client.get("/api/v1/repos?selected=true").json()["items"]
            return status, saved

        first, baseline = batch("a")
        self.assertEqual(first["state"], "succeeded")
        self.assertEqual(len(baseline), 2)
        failed, saved = batch("b", fail_second=True)
        self.assertEqual(failed["state"], "failed")
        self.assertEqual(failed["error_code"], "incomplete_tree")
        self.assertEqual(saved, baseline)
        recovered, updated = batch("c")
        self.assertEqual(recovered["state"], "succeeded")
        self.assertEqual([r["head_sha"] for r in updated], ["c"*40, "c"*40])
        for result in recovered["result"]:
            self.assertEqual(result["previous_sha"], "a"*40)
            self.assertEqual(result["modified"], 1)

    def test_route_evidence_backfills_once_and_leaves_with_student_history(self):
        body = b"from fastapi import FastAPI\napp = FastAPI()\n@app.get('/private_marker')\ndef home():\n    return 1"
        replies = snapshot("a", {"api.py": "1"})
        replies[2][0]["tree"][0]["size"] = len(body)
        history = ([dict(sha="a"*40, parents=[], author=dict(type="User", id=42))], False)
        with patch("analysis.read_blob", return_value=body):
            self.run_job(replies + [history])
        row = self.db.scalar(sa.select(Repository))
        old = row.analysis
        expected = [dict(skill="fastapi", kind="route", line=3)]
        self.assertEqual(old["file_history"][0]["change"].pop("evidence"), expected)
        sa.orm.attributes.flag_modified(row, "analysis")
        self.db.commit()
        with patch("sync.read_blob", return_value=body) as read:
            self.run_job(replies[:2] + [history], "backfill")
            self.run_job(replies[:2], "repeat")
            read.assert_called_once()
        saved = self.client.get("/api/v1/repos?selected=true").json()["items"][0]["analysis"]
        self.assertEqual(saved["file_history"][0]["change"]["evidence"], expected)
        self.assertNotIn("private_marker", str(saved))
        next_revision = snapshot("b", {"api.py": "2"})
        next_revision[2][0]["tree"][0]["size"] = len(body)
        other = ([dict(sha="b"*40, parents=[], author=dict(type="User", id=77))], False)
        with patch("analysis.read_blob", return_value=body):
            self.run_job(next_revision + [other], "team")
        self.assertEqual(row.analysis["file_history"], [dict(path="api.py", sha="b"*40, status="other")])

    def sync_route(self, head, body, author=42):
        replies = snapshot(head, {"main.py": head})
        replies[2][0]["tree"][0]["size"] = len(body)
        if b"import flask" in body:
            replies.append(([dict(sha=head*40, parents=[], author=dict(type="User", id=author))], False))
        with patch("analysis.read_blob", return_value=body):
            task = self.run_job(replies, head)
        self.assertEqual(task["state"], "succeeded")
        self.assertNotIn("main.py", str(task))
        return self.saved_routes()

    def saved_routes(self):
        return self.client.get("/api/v1/repos?selected=true").json()["items"][0]["saved_evidence"]

    def test_sql_passport_and_matching(self):
        from jobs import store_posting
        from test_jobs import sample

        report = self.sync_passport({"q.sql": b"-- note\nSELECT DISTINCT ON (secret_col) secret_col FROM secret_table;"},
                                    {"q.sql": ("b", 42)})
        self.assertNotIn("secret_", str(report))
        self.assertNotIn("_sql_checked", str(report))
        self.run_job(snapshot("a", {})[:2], "repeat-sql")
        ratings = self.client.get("/api/v1/skills").json()
        self.assertEqual([(r["slug"], r["level"]) for r in ratings], [("postgresql", 1), ("sql", 1)])
        pg, sql = [r["evidence"][0] for r in ratings]
        self.assertEqual(pg["url"], "https://github.com/student/demo/blob/" + "b"*40 + "/q.sql#L2")
        self.assertEqual(pg["kind"], "query")
        self.assertNotEqual(pg["id"], sql["id"])
        job = store_posting(self.db, sample(description="Required: SQL\nPreferred: Postgres"))
        self.db.commit()
        path = "/api/v1/jobs/" + str(job.id)
        for excluded in (False, True, False):
            self.client.patch("/api/v1/evidence/" + pg["id"], headers=self.headers, json={"excluded": excluded})
            match = self.client.get(path).json()["skill_match"]
            self.assertEqual(match["required"]["coverage"], .5)
            self.assertEqual(match["preferred"]["coverage"], 0 if excluded else .5)
        self.run_job(snapshot("c", {}), "deleted-sql")
        self.assertEqual(self.client.get("/api/v1/skills").json(), [])

    def test_teammate_sql_is_unrated(self):
        self.sync_passport({"q.sql": b"SELECT count(*) FROM orders"}, {"q.sql": ("b", 77)})
        self.assertEqual(self.client.get("/api/v1/skills").json(), [])

    def test_python_peer_and_wrong_test(self):
        files = {"calc.py": b"def cap(x): return x if x < 5 else 5",
                 "test_calc.py": b"from other import cap\ndef test_cap(): assert cap(9) == 5"}
        self.sync_passport(files, {"calc.py": ("b", 42), "test_calc.py": ("c", 42)})
        rating, = self.client.get("/api/v1/skills").json()
        self.assertEqual((rating["slug"], rating["level"]), ("python", 1))
        self.assertIsNone(rating["evidence"][0]["test"])

    def test_python_teammate_implementation(self):
        files = {"calc.py": b"def cap(x): return x if x < 5 else 5",
                 "test_calc.py": b"from calc import cap\ndef test_cap(): assert cap(9) == 5"}
        self.sync_passport(files, {"calc.py": ("b", 77), "test_calc.py": ("c", 42)})
        self.assertEqual(self.client.get("/api/v1/skills").json(), [])

    def test_python_without_imports_test_link_and_job_match(self):
        from jobs import store_posting
        from test_jobs import sample

        code = b"def private_marker(value):\n    return value if value > 0 else 0"
        check = b"from main import private_marker as clamp\ndef test_negative():\n    assert clamp(-1) == 0"
        replies = snapshot("a", {"main.py": "1", "test_main.py": "2"})
        for entry in replies[2][0]["tree"]:
            entry["size"] = 100
            replies.append(([dict(sha="a"*40, parents=[], author=dict(type="User", id=42))], False))
        with patch("analysis.read_blob", side_effect=[code, check]):
            self.assertEqual(self.run_job(replies, "python")["state"], "succeeded")
        self.run_job(replies[:2], "repeat")
        rating, = self.client.get("/api/v1/skills").json()
        self.assertEqual((rating["slug"], rating["level"]), ("python", 2))
        item, = rating["evidence"]
        self.assertEqual((item["kind"], item["line"], item["test"]["line"]), ("function", 1, 3))
        self.assertNotIn("private_marker", str(self.db.scalar(sa.select(Repository.analysis))))
        job = store_posting(self.db, sample(description="Required: Python, SQL"))
        self.db.commit()
        path = "/api/v1/jobs/" + str(job.id)
        def required():
            return self.client.get(path).json()["skill_match"]["required"]
        self.assertEqual(required()["coverage"], 0.5)
        self.assertEqual(required()["items"][1]["state"], "missing_evidence")
        for excluded in (True, False):
            self.client.patch("/api/v1/evidence/" + item["id"], headers=self.headers, json={"excluded": excluded})
            self.assertEqual(required()["coverage"], 0 if excluded else 0.5)
        edited = snapshot("b", {"main.py": "3"})
        edited[2][0]["tree"][0]["size"] = 100
        edited.append(([dict(sha="b"*40, parents=[], author=dict(type="User", id=77))], False))
        with patch("analysis.read_blob", return_value=code.replace(b"> 0", b"> 2")):
            self.assertEqual(self.run_job(edited, "changed")["state"], "succeeded")
        self.assertEqual(self.saved_routes(), [])
        self.assertEqual(required()["coverage"], 0)

    def test_student_test_addition_repeat_and_removal(self):
        app = b"import flask\napp = flask.Flask(__name__)\n@app.get('/')\ndef index():\n    return 1"
        test = b"from main import app\ndef test_home():\n    c = app.test_client()\n    assert c.get('/').status_code == 200"
        self.sync_route("a", app)
        def author(head, parents):
            return ([dict(sha=head*40, parents=parents, author=dict(type="User", id=42))], False)
        replies = snapshot("b", {"main.py": "a", "test_main.py": "2"})
        for entry in replies[2][0]["tree"]:
            entry["size"] = 100
        replies.extend([author("a", []), author("b", [{"sha": "a"*40}]),
                        (dict(sha="a"*40, tree=dict(sha="f"*40)), False),
                        snapshot("a", {"main.py": "a"})[2]])
        with patch("analysis.read_blob", return_value=test), patch("sync.read_blob", return_value=app):
            self.run_job(replies, "b")
        rating, = self.client.get("/api/v1/skills").json()
        self.assertEqual((rating["level"], rating["confidence"]), (2, "medium"))
        self.assertEqual(rating["evidence"][0]["test"]["url"],
                         "https://github.com/student/demo/blob/" + "b"*40 + "/test_main.py#L4")
        saved = self.client.get("/api/v1/repos?selected=true").json()
        self.assertNotIn("_checks", str(saved))
        self.assertNotIn("_test_links", str(saved))
        self.run_job(replies[:2], "repeat")
        self.assertEqual(self.client.get("/api/v1/skills").json(), [rating])
        teammate = ([dict(sha="c"*40, parents=[], author=dict(type="User", id=77))], False)
        edited = snapshot("c", {"main.py": "c", "test_main.py": "2"})
        for entry in edited[2][0]["tree"]:
            entry["size"] = 100
        with patch("analysis.read_blob", return_value=b"# comment\n" + app):
            self.run_job(edited + [teammate, author("b", [{"sha": "a"*40}])], "c")
        self.assertEqual(self.client.get("/api/v1/skills").json(), [rating])
        removed = snapshot("d", {"main.py": "c"})
        removed[2][0]["tree"][0]["size"] = 100
        self.run_job(removed + [teammate], "d")
        self.assertEqual(self.client.get("/api/v1/skills").json()[0]["level"], 1)

    def test_fastapi_matching_route_and_author_required(self):
        app = b"from fastapi import FastAPI\napp = FastAPI()\n@app.get('/x')\ndef index():\n    return 1"
        test = (b"from main import app\nfrom fastapi.testclient import TestClient\nclient = TestClient(app)\n"
                b"def test_x():\n    result = client.get('/x')\n    assert result.status_code == 200")
        for head, author, body, level in [
            ("a", 77, test, 1), ("b", 42, test.replace(b"/x", b"/y"), 1),
            ("c", 42, test.replace(b".get(", b".post("), 1), ("d", 42, test, 2)]:
            replies = snapshot(head, {"main.py": head, "test_app.py": head})
            for entry in replies[2][0]["tree"]:
                entry["size"] = 100
            for uid in (42, author):
                replies.append(([dict(sha=head*40, parents=[], author=dict(type="User", id=uid))], False))
            with patch("analysis.read_blob", side_effect=[app, body]):
                self.run_job(replies, head)
            rating, = self.client.get("/api/v1/skills").json()
            self.assertEqual(rating["level"], level)

        url = "/api/v1/evidence/" + rating["evidence"][0]["id"]
        self.assertEqual(self.client.patch(url, json={"excluded": True}, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/skills").json(), [])
        self.assertEqual(self.saved_routes(), [])
        self.run_job(snapshot("d", {})[:2], "repeat")
        self.assertEqual(self.client.get("/api/v1/skills/review").json()["excluded"][0]["test"]["line"], 6)
        self.assertEqual(self.client.patch(url, json={"excluded": False}, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/skills").json(), [rating])

    def test_original_route_survives_edits_and_retires_on_removal(self):
        base = b"import flask\napp = flask.Flask(__name__)\n"
        code = base + b"@app.get('/private_marker')\ndef home():\n    return 1"
        first = self.sync_route("a", code)
        self.assertEqual(len(first), 1)
        rating, = self.client.get("/api/v1/skills").json()
        self.assertEqual((rating["slug"], rating["evidence"][0]["id"]), ("flask", first[0]["id"]))
        self.assertEqual(first[0]["line"], 3)
        self.assertEqual(first[0]["sha"], "a"*40)
        self.assertNotIn("private_marker", str(first))
        self.run_job(snapshot("a", {})[:2], "repeat")
        self.assertEqual(self.saved_routes(), first)
        self.assertEqual(self.sync_route("b", b"# moved\n" + code, 77), first)
        failed = self.run_job(snapshot("c", {}, True), "failure")
        self.assertEqual(failed["state"], "failed")
        self.assertEqual(self.saved_routes(), first)
        self.assertEqual(self.sync_route("d", b"import", 77), [])
        self.assertEqual(self.client.get("/api/v1/skills").json(), [])
        self.assertIsNotNone(self.db.scalar(sa.select(Evidence.id)))
        self.assertEqual(self.sync_route("e", b"# checked\n" + code, 77), first)
        self.assertEqual(self.client.get("/api/v1/skills").json(), [rating])
        self.assertEqual(self.sync_route("f", base, 77), [])
        self.assertEqual(self.client.get("/api/v1/skills").json(), [])
        self.assertIsNone(self.db.scalar(sa.select(Evidence.id)))

    def test_citations_are_private_and_deleted_with_file_or_selection(self):
        code = b"import flask\napp = flask.Flask(__name__)\n@app.route('/')\ndef index():\n    return 1"
        self.assertEqual(len(self.sync_route("a", code)), 1)
        self.run_job(snapshot("b", {}), "remove-file")
        self.assertIsNone(self.db.scalar(sa.select(Evidence.id)))
        self.assertEqual(len(self.sync_route("c", code)), 1)
        owner, headers = self.client, self.headers
        self.client = self.browser()
        self.account(98, "other")
        self.login()
        self.assertEqual(self.client.get("/api/v1/repos?selected=true").json()["items"], [])
        url = "/api/v1/repos/" + self.repo["id"]
        self.assertEqual(self.client.delete(url, headers=self.headers).status_code, 404)
        self.assertEqual(owner.delete(url, headers=headers).status_code, 204)
        self.assertIsNone(self.db.scalar(sa.select(Evidence.id)))

    def test_day_15_citations_backfill_without_new_commit(self):
        code = b"import flask\napp = flask.Flask(__name__)\n@app.route('/')\ndef index():\n    return 1"
        self.sync_route("a", code)
        self.db.execute(sa.delete(Evidence))
        self.db.commit()
        with patch("sync.read_blob", return_value=code) as read:
            self.run_job(snapshot("a", {})[:2], "backfill")
            self.run_job(snapshot("a", {})[:2], "repeat")
            read.assert_called_once()
        self.assertEqual(len(self.saved_routes()), 1)

    def test_day_15_upgrade_after_teammate_edit(self):
        code = b"import flask\napp = flask.Flask(__name__)\n@app.route('/')\ndef index():\n    return 1"
        self.sync_route("a", code)
        row = self.db.scalar(sa.select(Repository))
        row.analysis = {k: v for k, v in row.analysis.items() if k != "evidence_synced"}
        self.db.execute(sa.delete(Evidence))
        self.db.commit()
        with patch("sync.read_blob", return_value=code) as read:
            saved = self.sync_route("b", b"# change\n" + code, 77)
            self.assertEqual(read.call_args.args[2], "a"*40)
        self.assertEqual([(e["line"], e["sha"]) for e in saved], [(3, "a"*40)])

    def test_compare_only_verified_parent_and_retry_on_same_head(self):
        replies = snapshot("a", {"main.py": "1"})
        current = b"import flask\nif ready:\n    flask.jsonify('discard_me')"
        replies[2][0]["tree"][0]["size"] = len(current)
        history = ([dict(sha="e"*40, parents=[dict(sha="b"*40)],
                         author=dict(type="User", id=42))], False)
        parent = (dict(sha="b"*40, tree=dict(sha="c"*40)), False)
        old = b"import flask"
        tree = dict(sha="c"*40, truncated=False, tree=[
            dict(type="blob", path="main.py", sha="2"*40, size=len(old))])
        with patch("analysis.read_blob", return_value=current), patch("sync.read_blob") as read:
            self.run_job(replies + [history, parent, (tree | {"truncated": True}, False)])
            saved = self.db.scalar(sa.select(Repository.analysis))
            self.assertEqual(saved["file_history"][0]["change"], {"kind": "unavailable"})
            read.assert_not_called()
            read.side_effect = [old, current]
            self.run_job(replies[:2] + [history, parent, (tree, False)], "retry")
            self.assertEqual([call.args[2] for call in read.call_args_list], ["2"*40, "1"*40])
            self.run_job(replies[:2], "repeat")
            report = self.client.get("/api/v1/repos?selected=true").json()["items"][0]["analysis"]
            self.assertNotIn("discard_me", str(report))
            self.assertEqual(report["file_history"][0]["change"], dict(
                kind="logic_added", added=2, removed=0, calls_delta=1, flow_delta=1, evidence=[]))

    def test_missing_parent_path_is_not_a_new_implementation(self):
        replies = snapshot("a", {"new.py": "1"})
        replies[2][0]["tree"][0]["size"] = 12
        replies.extend([
            ([dict(sha="a"*40, parents=[dict(sha="b"*40)], author=dict(type="User", id=42))], False),
            (dict(sha="b"*40, tree=dict(sha="c"*40)), False),
            (dict(sha="c"*40, truncated=False, tree=[
                dict(type="blob", path="old.py", sha="1"*40, size=12)]), False)])
        with patch("analysis.read_blob", return_value=b"import flask"):
            self.run_job(replies)
        report = self.db.scalar(sa.select(Repository.analysis))
        self.assertEqual(report["file_history"][0]["change"], {"kind": "no_baseline"})

    def test_team_history_is_bounded_and_retries_without_reparsing(self):
        files = {"requirements.txt": "1", "a.py": "2", "b.py": "3", "c.py": "4"}
        replies = snapshot("a", files)
        for entry in replies[2][0]["tree"]:
            entry["size"] = 12
        other = ([dict(sha="e"*40, parents=[], author=dict(type="User", id=77),
                       committer=dict(type="User", id=42))], False)
        with patch("analysis.read_blob", side_effect=[b"redis", b"import flask", b"import pandas",
                                                       b"import django"]) as read:
            self.run_job(replies + [other, HTTPException(429)])
            report = self.db.scalar(sa.select(Repository.analysis))
            self.assertEqual(report["file_history"], [
                dict(path="a.py", sha="e"*40, status="other"),
                dict(path="b.py", status="unavailable")])
            self.run_job(replies[:2] + [([dict(sha="f"*40, parents=[], author=None)], False)], "retry")
            updated = self.db.scalar(sa.select(Repository.analysis))
            self.assertEqual(updated["file_history"][1]["status"], "unknown")
            self.assertEqual(read.call_count, 4)
            self.assertNotIn("comparison", updated)

    def test_uncertain_commit_authorship(self):
        change = dict(sha="e"*40, parents=[], author=dict(type="User", id=42))
        for author in (None, {"type": "Bot", "id": 42}, {"type": "User", "id": "42"}):
            self.assertEqual(describe_change([change | {"author": author}], 42)["status"], "unknown")
        self.assertEqual(describe_change([change | {"parents": [{}, {}]}], 42)["status"], "merge")
        for value in (None, [], [{"sha": "../invalid"}]):
            self.assertEqual(describe_change(value, 42), {"status": "unavailable"})

    def test_report_is_incremental_and_removed_with_selection(self):
        def fixture(head, files):
            replies = snapshot(head, files)
            for entry in replies[2][0]["tree"]:
                entry["size"] = 32
            return replies + [([dict(sha=head*40, author=None, parents=[])], False)]

        def saved():
            return self.client.get("/api/v1/repos?selected=true").json()["items"][0]["analysis"]

        with patch("analysis.read_blob", side_effect=[b"fastapi==1", b"import pandas # raw_marker",
                                                     b"import flask"]) as read:
            self.run_job(fixture("a", {"requirements.txt": "1", "app.py": "2"}))
            first = saved()
            self.assertNotIn("comparison", first)
            self.assertEqual([s["technologies"] for s in first["sources"]], [["FastAPI"], ["pandas"]])
            self.assertNotIn("raw_marker", str(first))
            self.run_job(fixture("b", {"requirements.txt": "1", "app.py": "3"}), "edit")
            self.assertEqual(read.call_count, 3)
            self.assertEqual(saved()["sources"][1]["technologies"], ["Flask"])
            self.assertEqual(saved()["comparison"], {
                "previous_sha": "a"*40,
                "changes": [
                    dict(path="app.py", status="detected", technologies=["Flask"]),
                    dict(path="app.py", status="no_longer_detected", technologies=["pandas"]),
                ],
            })
            task = self.run_job(fixture("c", {"app.py": "3"}), "delete")
            self.assertNotIn("FastAPI", str(task))
            self.assertEqual(read.call_count, 3)
            latest = saved()
            self.assertEqual(len(latest["sources"]), 1)
            self.assertNotIn("FastAPI", str(latest["sources"]))
            self.assertEqual(latest["comparison"], {
                "previous_sha": "b"*40,
                "changes": [dict(path="requirements.txt", status="path_removed", technologies=["FastAPI"])],
            })
            self.run_job(fixture("c", {"app.py": "3"})[:2], "unchanged")
            self.assertEqual(saved(), latest)
        with patch("analysis.read_blob", side_effect=HTTPException(502)):
            self.assertEqual(self.run_job(fixture("d", {"app.py": "4"})[:3], "fail")["state"], "queued")
            self.assertEqual(self.db.scalar(sa.select(Repository.head_sha)), "c"*40)
            self.assertEqual(saved(), latest)
        self.client.delete("/api/v1/repos/" + self.repo["id"], headers=self.headers)
        self.assertIsNone(self.db.scalar(sa.select(Repository.analysis)))

    def test_unreadable_file_is_not_a_removal(self):
        with patch("analysis.read_blob", side_effect=[b"import flask", b"import", b"import flask"]):
            for head in "abc":
                replies = snapshot(head, {"main.py": head})
                replies[2][0]["tree"][0]["size"] = 12
                if head != "b":
                    replies.append(([], False))
                self.run_job(replies, head)
                report = self.db.scalar(sa.select(Repository.analysis))
                if head == "b":
                    self.assertEqual(report["sources"], [])
                    self.assertEqual(report["comparison"]["changes"][0]["status"], "unchecked")
            self.assertEqual(report["comparison"]["changes"][0]["status"], "detected")

    def test_existing_index_gets_analyzed_even_if_revision_matches(self):
        self.db.execute(sa.update(Repository).values(head_sha="a"*40, file_index={"app.ts": "1"*40}))
        self.db.commit()
        self.run_job(snapshot("a", {"app.ts": "1"}))
        self.assertEqual(self.db.scalar(sa.select(Repository.analysis))["languages"], {"TypeScript": 1})

    def test_preserve_previous_index_and_retry(self):
        self.run_job(snapshot("a", {"keep": "1"}))
        failed = self.run_job(snapshot("b", {}, True), "truncated")
        self.assertEqual(failed["error_code"], "incomplete_tree")
        blocked = self.run_job([(SAMPLE | {"private": True}, False)], "private")
        self.assertEqual(blocked["error_code"], "access_changed")
        retry = self.run_job([HTTPException(429, headers={"Retry-After": "120"})], "limited")
        self.assertEqual(retry["state"], "queued")
        self.assertFalse(process_next(self.db))
        self.assertEqual(self.db.scalar(sa.select(Repository.head_sha)), "a"*40)
        self.assertEqual(self.db.scalar(sa.select(Repository.file_index)), {"keep": "1"*40})

    def test_replay_and_ownership(self):
        self.assertEqual(self.submit(ids=[15, 16]).status_code, 404)
        self.assertEqual(self.submit(ids=[]).status_code, 422)
        self.assertEqual(self.submit(ids=[15, 15]).status_code, 422)
        self.assertEqual(self.client.post("/api/v1/sync", json={"github_ids": [15]},
                        headers={"Idempotency-Key": "x"}).status_code, 403)
        task = self.submit().json()
        self.assertEqual(self.submit().json(), task)
        self.assertEqual(self.submit(ids=[33]).status_code, 409)
        self.account(98, "other")
        self.login()
        self.assertEqual(self.client.get("/api/v1/tasks/" + task["task_id"]).status_code, 404)
        self.assertEqual(self.submit().status_code, 404)

    def test_removed_project_is_never_fetched(self):
        task = self.submit().json()
        self.client.delete("/api/v1/repos/" + self.repo["id"], headers=self.headers)
        with patch("sync.github") as fetch:
            process_next(self.db)
            fetch.assert_not_called()
        status = self.client.get("/api/v1/tasks/" + task["task_id"]).json()
        self.assertEqual(status["error_code"], "selection_removed")
