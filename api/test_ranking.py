import unittest

from matching import compare
from ranking import explain, weighted_score


class RankingTest(unittest.TestCase):
    def test_documented_example_and_missing_components(self):
        self.assertEqual(weighted_score(dict(required=1, preferred=None, semantic=.8)), 96)
        self.assertEqual(weighted_score(dict(required=.5, preferred=1)), 65)
        self.assertEqual(weighted_score(dict(preferred=.5)), 50)
        self.assertEqual(weighted_score(dict(required=0)), 0)
        self.assertIsNone(weighted_score({}))

    def test_unranked_reasons_and_gaps(self):
        rows = [dict(slug="docker", priority="required"), dict(slug="sql", priority="mentioned")]
        match = compare(rows, [])
        self.assertEqual(explain(match, None, 2027, {})["unranked_reason"], "outside_passport")
        self.assertEqual(explain(compare([], []), None, None, {})["unranked_reason"], "no_requirements")
        rows.append(dict(slug="python", priority="preferred"))
        match = compare(rows, [])
        result = explain(match, 2026, None, {})
        self.assertEqual((result["eligibility"], result["score"]), ("unknown", 0))
        self.assertEqual(result["gaps"], ["python"])
        self.assertEqual(result["unassessed"], ["docker"])
        self.assertIsNone(explain(match, 2026, 2027, {})["score"])
        self.assertEqual(explain(match, 2027, 2027, {"payment": "fee"})["unranked_reason"], "warning")
