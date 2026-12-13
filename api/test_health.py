import unittest

from fastapi.testclient import TestClient

from main import app


class HealthTest(unittest.TestCase):
    def test_public_probe(self):
        with TestClient(app) as client:
            response = client.get("/api/v1/health")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"status": "ok"})
            self.assertNotIn("set-cookie", response.headers)
            self.assertEqual(client.post("/api/v1/health").status_code, 405)
