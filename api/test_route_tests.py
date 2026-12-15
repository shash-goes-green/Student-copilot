import ast
import unittest

from route_tests import new_assertions, target


FAST = """from fastapi.testclient import TestClient as Client
from api.main import app as service
client = Client(service)
def test_health():
    response = client.get('/health')
    assert response.status_code == 200
"""


class AssertionTest(unittest.TestCase):
    def checks(self, source, before=""):
        return new_assertions(ast.parse(before), ast.parse(source))

    def test_match_exact_target_and_line(self):
        checks = self.checks(FAST)
        self.assertEqual(checks, [dict(target=target("api/main.py", "app", "fastapi", "get", "/health"), line=6)])
        self.assertNotIn("health", str(checks))
        for wrong in ("api/other.py", "main.py"):
            self.assertNotEqual(checks[0]["target"], target(wrong, "app", "fastapi", "get", "/health"))

    def test_flask_direct_request(self):
        source = """from server import app
def test_create():
    c = app.test_client()
    assert c.post('/items').status_code == 201
"""
        self.assertEqual(self.checks(source), [
            dict(target=target("server.py", "app", "flask", "post", "/items"), line=4)])

    def test_no_credit_for_unrelated_or_existing_assertions(self):
        for source in (FAST.replace("response.status_code", "other.status_code"),
                       FAST + "\nclient = fake()",
                       FAST + "\ndef test_health(): pass",
                       FAST.replace("def test_", "def helper_"),
                       FAST.replace("200", "expected"),
                       FAST.replace("assert response", "response = fake()\n    assert response"),
                       FAST.replace("fastapi.testclient", "fake"),
                       FAST.replace("def test_", "@skip\ndef test_"),
                       FAST.replace("assert response.status_code == 200", "assert True")):
            self.assertEqual(self.checks(source), [])
        self.assertEqual(self.checks(FAST + "# edit", FAST), [])
        self.assertEqual(self.checks(FAST.replace("test_health", "test_new"), FAST), [])
