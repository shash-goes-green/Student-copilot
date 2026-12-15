from unittest.mock import patch

import httpx

from test_identity import SignedInCase

URL = "/api/v1/repos"
SAMPLE = {"id": 15, "full_name": "student/demo", "owner": {"id": 42}, "private": False, "fork": False}


class RepositoryTest(SignedInCase):
    def setUp(self):
        super().setUp()
        self.get = self.enterContext(patch("repositories.httpx.get"))

    def reply(self, data, status=200, **headers):
        self.get.return_value = httpx.Response(status, json=data, headers=headers,
            request=httpx.Request("GET", "https://api.github.com/users/student/repos"))

    def choose(self):
        return self.client.put(URL + "/15", headers=self.headers, json={"name": "demo"})

    def test_listing_and_next_page(self):
        self.assertEqual(self.client.get(URL).status_code, 401)
        self.login()
        self.reply([SAMPLE, SAMPLE | {"private": True}, SAMPLE | {"owner": {"id": 7}}],
                   link='<https://api.github.com/users/student/repos?page=3>; rel="next"')
        result = self.client.get(URL + "?cursor=2&limit=3").json()
        self.assertEqual(result["next_cursor"], 3)
        self.assertEqual([r["full_name"] for r in result["items"]], ["student/demo"])
        self.assertFalse(result["items"][0]["selected"])
        self.assertEqual(self.get.call_args.kwargs["params"]["page"], 2)
        self.assertNotIn("Authorization", self.get.call_args.kwargs["headers"])
        self.assertEqual(self.client.get(URL + "?limit=101").status_code, 422)
        self.assertEqual(self.client.get(URL + "?cursor=0").status_code, 422)

    def test_persistence_isolation_and_removal(self):
        self.login()
        self.reply(SAMPLE)
        saved = self.choose().json()
        self.assertTrue(saved["selected"])
        self.assertIsNone(saved["head_sha"])
        self.assertEqual(self.choose().json(), saved)
        self.login()
        self.reply([SAMPLE])
        self.assertEqual(self.client.get(URL).json()["items"], [saved])
        self.get.reset_mock()
        self.assertEqual(self.client.get(URL + "?selected=true").json()["items"], [saved])
        self.get.assert_not_called()
        path = URL + "/" + saved["id"]
        self.assertEqual(self.client.delete(path).status_code, 403)
        self.account(84, "another")
        self.login()
        self.assertEqual(self.client.get(URL + "?selected=true").json()["items"], [])
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 404)
        self.account(42, "student")
        self.login()
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 204)
        self.assertEqual(self.client.get(URL + "?selected=true").json()["items"], [])

    def test_invalid_selections(self):
        self.login()
        self.assertEqual(self.client.put(URL + "/15", json={"name": "demo"}).status_code, 403)
        for name in ("..", "../demo", "x/y"):
            self.assertEqual(self.client.put(URL + "/15", headers=self.headers,
                                             json={"name": name}).status_code, 422)
        self.get.assert_not_called()
        for change in ({"private": True}, {"owner": {"id": 77}}, {"id": 33}, {"visibility": "internal"}):
            self.reply(SAMPLE | change)
            self.assertEqual(self.choose().status_code, 404)
        self.assertEqual(self.client.get(URL + "?selected=true").json()["items"], [])

    def test_errors_and_rate_limit(self):
        self.login()
        self.reply([], 403, **{"x-ratelimit-remaining": "0", "retry-after": "120"})
        response = self.client.get(URL)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["retry-after"], "120")
        self.reply([], 404)
        self.assertEqual(self.client.get(URL).status_code, 404)
        self.get.side_effect = httpx.TimeoutException("private detail")
        response = self.client.get(URL)
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private detail", response.text)
