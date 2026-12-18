import unittest

from skill_rules_v1 import CATALOG, extract


class SkillRulesTest(unittest.TestCase):
    def test_taxonomy(self):
        self.assertEqual(len(CATALOG), 30)
        for slug, row in CATALOG.items():
            for name in [row["name"], *row["aliases"]]:
                self.assertEqual(list(extract("", name)), [slug])

    def test_boundaries(self):
        self.assertFalse(extract("", "C# C-level NoSQL Node.js GitHub react to issues and express interest"))
        self.assertEqual(set(extract("", "JavaScript C++ React.js Postgres GitHub Actions")),
                         {"javascript", "cpp", "react", "postgresql", "github-actions"})

    def test_context_and_evidence(self):
        result = extract("JS Developer", "Preferred:\nJS and K8s\nRequirements\n  • JavaScript, SQL\n"
                         "Benefits:\nDocker club\nPython required, React preferred")
        self.assertEqual(result["javascript"], dict(priority="required", original_text="  • JavaScript, SQL",
                                                    source="description", line=4))
        self.assertEqual({key: value["priority"] for key, value in result.items()},
                         dict(javascript="required", kubernetes="preferred", sql="required",
                              docker="mentioned", python="required", react="preferred"))

    def test_uncertainty(self):
        result = extract("Flask Developer", "Must have Python or Java. Docker not required; SQL is a plus")
        self.assertEqual(result["flask"]["source"], "title")
        self.assertEqual(result["sql"]["priority"], "preferred")
        for slug in ("flask", "python", "java", "docker"):
            self.assertEqual(result[slug]["priority"], "mentioned")
