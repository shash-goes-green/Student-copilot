import os
from pathlib import Path
from alembic import command
from alembic.config import Config
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from datetime import datetime, timezone, timedelta

import httpx
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import identity
from database import LoginSession, User, get_session
from main import app

START = "/api/v1/auth/github"
CALLBACK = START + "/callback"
ME = "/api/v1/me"
LOGOUT = "/api/v1/logout"


class SignedInCase(unittest.TestCase):
    def setup_database(self):
        engine = sa.create_engine("sqlite://", poolclass=StaticPool,
                                  connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)
        config = Config(str(Path(__file__).with_name("alembic.ini")))
        with engine.begin() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
        self.db = Session(engine)

    def setUp(self):
        self.setup_database()
        self.addCleanup(self.db.close)
        app.dependency_overrides[get_session] = lambda: self.db
        self.addCleanup(app.dependency_overrides.clear)
        self.enterContext(patch.dict(os.environ, GITHUB_CLIENT_ID="test", GITHUB_CLIENT_SECRET="dummy"))
        self.enterContext(patch.dict(identity.pending, clear=True))
        self.enterContext(patch.dict(identity.limits, clear=True))
        self.client = self.browser()
        self.provider = self.enterContext(patch("identity.httpx.Client")).return_value.__enter__.return_value
        self.provider.post.return_value.raise_for_status.return_value.json.return_value = {"access_token": "mock"}
        self.account(42, "student")

    def browser(self):
        return self.enterContext(TestClient(app, base_url="https://localhost", follow_redirects=False))

    def account(self, uid, login):
        self.provider.get.return_value.raise_for_status.return_value.json.return_value = {"id": uid, "login": login}

    def start(self):
        response = self.client.get(START)
        self.assertEqual(response.status_code, 302)
        url = urlsplit(response.headers["location"])
        self.assertEqual(url.hostname, "github.com")
        query = parse_qs(url.query)
        self.assertEqual(query["redirect_uri"], [identity.CALLBACK])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertNotIn("dummy", url.query)
        return {"code": "example", "state": query["state"][0]}

    def login(self):
        params = self.start()
        response = self.client.get(CALLBACK, params=params)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["location"], identity.ORIGIN + "/dashboard")
        for flag in ("Secure", "HttpOnly", "SameSite=lax"):
            self.assertIn(flag, response.headers.get_list("set-cookie")[-1])
        self.assertEqual(self.client.get(CALLBACK, params=params).status_code, 400)
        result = self.client.get(ME)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["cache-control"], "no-store")
        self.headers = {"Origin": identity.ORIGIN, "X-CSRF-Token": result.json()["csrf_token"],
                        "Idempotency-Key": "logout-1"}
        return result.json()

class IdentityTest(SignedInCase):
    def test_ranked_roles_survive_login_and_stay_private(self):
        first = self.login()
        self.assertEqual(first["target_roles"], [])
        self.assertIn("Backend Developer", [r["name"] for r in first["role_options"]])
        choices = ["Backend Dev", "  Robotics   Intern ", "Data Engineer", "QA Engineer", "DevOps"]
        saved = self.client.patch(ME, headers=self.headers, json={"target_roles": choices}).json()
        expected = ["Backend Developer", "Robotics Intern", "Data Engineer", "QA Engineer", "DevOps Engineer"]
        self.assertEqual(saved["target_roles"], expected)
        self.assertEqual(saved["role"], expected[0])
        self.assertEqual(self.client.patch(ME, headers=self.headers, json={"role": "Tester"}).status_code, 409)
        self.client.patch(ME, headers=self.headers, json={"location": "Pune"})
        self.assertEqual(self.login()["target_roles"], expected)
        changed = [expected[1], expected[0]]
        updated = self.client.patch(ME, headers=self.headers, json={"target_roles": changed}).json()
        self.assertEqual(updated["role"], changed[0])
        self.assertEqual(updated["target_roles"], changed)
        self.account(77, "other")
        other = self.login()
        self.assertEqual(other["target_roles"], [])
        self.assertNotIn("Robotics Intern", str(other["role_options"]))
        self.account(42, "student")
        self.assertEqual(self.login()["target_roles"], changed)

    def test_reject_invalid_role_sets_atomically(self):
        self.login()
        self.client.patch(ME, headers=self.headers, json={"role": "Original"})
        for invalid in ([], None, [" "], ["x"*121], ["x", 9], ["a"]*6,
                        ["Backend Developer", "backend ENGINEER"], ["Test  Dev", " test dev "]):
            response = self.client.patch(ME, headers=self.headers,
                json={"target_roles": invalid, "degree": "Changed"})
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.client.patch(ME, headers=self.headers,
            json={"role": "x", "target_roles": ["test"]}).status_code, 422)
        self.assertEqual(self.client.patch(ME, json={"target_roles": ["test"]}).status_code, 403)
        after = self.client.get(ME).json()
        self.assertIsNone(after["degree"])
        self.assertEqual(after["target_roles"], ["Original"])

    def test_returning_student(self):
        self.assertEqual(self.client.get(ME).status_code, 401)
        first = self.login()
        raw = self.client.cookies[identity.SESSION]
        self.assertEqual(self.db.scalar(sa.select(LoginSession.token_hash)), identity.digest(raw))
        self.assertIsNone(self.db.scalar(sa.select(User.encrypted_token)))
        profile = {"degree": "BTech", "grad_year": 2028, "location": "Pune", "role": "Engineer"}
        self.assertEqual(self.client.patch(ME, json=profile, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.post(LOGOUT, headers=self.headers).status_code, 204)
        self.assertNotIn(identity.SESSION, self.client.cookies)
        self.client.cookies.set(identity.SESSION, raw, domain="localhost.local", path="/")
        self.assertEqual(self.client.get(ME).status_code, 401)
        self.account(42, "renamed")
        second = self.login()
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(second["login"], "renamed")
        self.assertNotEqual(raw, self.client.cookies[identity.SESSION])
        for key, value in profile.items():
            self.assertEqual(second[key], value)

    def test_isolation_and_rotation(self):
        first = self.login()
        raw = self.client.cookies[identity.SESSION]
        self.client.patch(ME, headers=self.headers, json={"degree": "BTech"})
        self.account(99, "another")
        other = self.login()
        self.assertNotEqual(first["id"], other["id"])
        self.assertIsNone(other["degree"])
        browser = self.browser()
        browser.cookies.set(identity.SESSION, raw)
        self.assertEqual(browser.get(ME).status_code, 401)

    def test_invalid_writes_and_expiration(self):
        self.login()
        for change in ({"Origin": "https://other.example"}, {"X-CSRF-Token": "bad"}):
            headers = self.headers | change
            self.assertEqual(self.client.patch(ME, headers=headers, json={"role": "x"}).status_code, 403)
            self.assertEqual(self.client.post(LOGOUT, headers=headers).status_code, 403)
        for bad in ({"login": "replace"}, {"id": 2}, {"grad_year": -1}):
            self.assertEqual(self.client.patch(ME, headers=self.headers, json=bad).status_code, 422)
        self.db.scalar(sa.select(LoginSession)).expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        self.db.commit()
        self.assertEqual(self.client.get(ME).status_code, 401)

    def test_browser_binding_and_failures(self):
        params = self.start()
        self.assertEqual(self.browser().get(CALLBACK, params=params).status_code, 400)
        self.assertEqual(self.client.get(CALLBACK, params=params | {"state": "bad"}).status_code, 400)
        self.assertEqual(self.client.get(CALLBACK, params=self.start() | {"code": ""}).status_code, 400)
        params = self.start()
        with patch("identity.time.monotonic", return_value=10**12):
            self.assertEqual(self.client.get(CALLBACK, params=params).status_code, 400)
        self.provider.post.assert_not_called()
        self.provider.post.side_effect = httpx.ConnectError("private details")
        response = self.client.get(CALLBACK, params=self.start())
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private details", response.text)
        self.assertNotIn(identity.SESSION, self.client.cookies)

    def test_unconfigured_and_throttled(self):
        with patch.dict(os.environ, GITHUB_CLIENT_SECRET=""):
            self.assertEqual(self.client.get(START).status_code, 503)
        for _ in range(30):
            self.start()
        self.assertEqual(self.client.get(START).status_code, 429)
