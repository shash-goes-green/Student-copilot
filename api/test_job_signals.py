import unittest

from job_signals import extract, for_student
from test_jobs import sample


class SignalTest(unittest.TestCase):
    def test_student_clues_and_experience(self):
        data = extract(sample(description="0–2 years of hands-on experience preferred\nBatch of 2025-2027"))
        self.assertEqual(data["stage"], "internship")
        self.assertEqual(data["experience"], ["0–2 years of hands-on experience preferred"])
        self.assertEqual(data["years"], [2025, 2026, 2027])
        self.assertEqual(for_student(data, 2026)["year_check"], "listed")
        self.assertEqual(for_student(data, 2028)["year_check"], "not_listed")
        self.assertEqual(for_student(data, None)["year_check"], "unknown")
        self.assertNotIn("year_check", data)

    def test_unrelated_numbers_and_labels(self):
        data = extract(sample(title="Internal Audit Lead", description=
            "Founded in 2026. Mentor interns. Remote interviews in a hybrid environment.\n"
            "Graduating in 2027 or later. 8+ years of experience."))
        self.assertIsNone(data["stage"])
        self.assertIsNone(data["workplace"])
        self.assertEqual(data["years"], [])
        self.assertEqual(data["experience"], ["8+ years of experience"])
        self.assertEqual(for_student(None, 2027)["year_check"], "unknown")

    def test_explicit_fresher_and_work_modes(self):
        data = extract(sample(title="Engineer", description=
            "Freshers are welcome. No prior experience required.\n2026 and 2028 graduates\nWork mode: hybrid"))
        self.assertEqual((data["stage"], data["workplace"]), ("entry", "hybrid"))
        self.assertEqual(data["experience"], ["No prior experience required"])
        self.assertEqual(data["years"], [2026, 2028])
        self.assertEqual(extract(sample(description="This is an onsite internship"))["workplace"], "onsite")
        self.assertEqual(extract(sample(location="Remote"))["workplace"], "remote")
        self.assertIsNone(extract(sample(location="Remote or on-site"))["workplace"])
        self.assertEqual(extract(sample(location="Remote", workplace_type="onsite"))["workplace"], "onsite")

    def test_zero_ranges_and_fresher_wording(self):
        for text in ("Freshers welcome — no prior experience required", "Experience: 0-3 Yrs",
                     "• 0–3 years in logistics", "0 to 1 year of work experience"):
            self.assertEqual(extract(sample(title="Associate", description=text))["stage"], "entry")
        for text in ("Not a fresher — prior experience mandatory", "Serve children aged 0-3 years",
                     "10-13 years of experience", "Internally staffed team"):
            self.assertIsNone(extract(sample(title="Associate", description=text))["stage"])

    def test_warn_on_explicit_requests_not_safety_advice(self):
        data = extract(sample(description="Please pay a registration fee. Send your OTP now."))
        self.assertEqual(set(data["warnings"]), {"credentials", "payment"})
        advice = "Never share your OTP. Do not pay to apply. No security deposit is required."
        self.assertEqual(extract(sample(description=advice))["warnings"], {})
