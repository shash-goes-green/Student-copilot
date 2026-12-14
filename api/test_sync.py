"""Exercise repository sync without external GitHub requests."""
from unittest.mock import patch

import httpx
import sqlalchemy as sa
from fastapi import HTTPException

from database import Repository
from sync import process_next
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
