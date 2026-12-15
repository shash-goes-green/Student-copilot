import unittest

from contributions import compare_python


class ContributionTest(unittest.TestCase):
    def test_minor_edits_and_imports(self):
        before = b"def load():\n    return 1"
        after = b'def load():\n    """Docs"""\n    import redis\n    return   1  # typo'
        self.assertEqual(compare_python(before, after)["kind"], "no_signal")
        self.assertEqual(compare_python(b"", b"import pandas")["kind"], "no_signal")

    def test_logic_and_removal(self):
        code = b"if ready:\n    fetch()"
        self.assertEqual(compare_python(b"", code), dict(
            kind="logic_added", added=2, removed=0, calls_delta=1, flow_delta=1))
        self.assertEqual(compare_python(code, b"")["kind"], "removed")
        change = compare_python(b"fetch(1)", b"fetch(2)")
        self.assertEqual(change["kind"], "statements_changed")
        self.assertEqual(change["calls_delta"], 0)

    def test_invalid_input_and_no_execution(self):
        for invalid in (b"if", b"\xff", b"x"*65537):
            self.assertEqual(compare_python(invalid, b"fetch()"), {"kind": "unreadable"})
        self.assertEqual(compare_python(b"", b"raise RuntimeError()")["calls_delta"], 1)
