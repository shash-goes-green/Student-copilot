import unittest

from matching import compare


class ComparisonTest(unittest.TestCase):
    def test_points_and_priority(self):
        rows = [dict(slug="fastapi", priority="required"), dict(slug="python", priority="required"),
                dict(slug="flask", priority="preferred"), dict(slug="sql", priority="mentioned")]
        citation = dict(project="demo", url="route", test=None)
        for level in (1, 2, 3):
            with self.subTest(level=level):
                evidence = [citation]
                if level > 1:
                    evidence.append(dict(citation, test=dict(url="test")))
                ratings = [dict(slug="fastapi", level=level, evidence=evidence)]
                result = compare(rows, ratings)
                group = result["required"]
                self.assertEqual(group["coverage"], 0.25 if level == 1 else 0.5)
                api, python = group["items"]
                self.assertEqual(api["state"], "partial" if level == 1 else "covered")
                self.assertEqual(api["citation"]["test_url"], None if level == 1 else "test")
                self.assertEqual(python["state"], "missing_evidence")
                self.assertEqual(result["preferred"]["coverage"], 0)
                self.assertEqual(result["preferred"]["items"][0]["state"], "missing_evidence")

    def test_no_known_requirements(self):
        for rows in ([], [dict(slug="fastapi", priority="mentioned")]):
            result = compare(rows, [])
            for priority in ("required", "preferred"):
                self.assertEqual(result[priority], dict(items=[], coverage=None))
