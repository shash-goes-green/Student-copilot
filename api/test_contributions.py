import unittest

from contributions import compare_python


class ContributionTest(unittest.TestCase):
    def test_python_function_sample(self):
        code = b"def clamp(value):\n    return value if value > 0 else 0"
        for example in (code, b"def total(xs):\n    return sum(i for i in xs)",
                        b"def valid(x):\n    if x:\n        return True\n    return False"):
            self.assertEqual(compare_python(b"", example)["evidence"],
                             [dict(skill="python", kind="function", line=1)])
        for example in (b"import math", b"def stub(x): pass", b"def echo(x): return x",
                        b"def wrap(x): return str(x)", b"def flag(x): return 1 if ready else 0",
                        b"def x(y):\n    if y: print(y)", b"@decorator\n" + code,
                        code.replace(b"clamp", b"test_clamp")):
            self.assertEqual(compare_python(b"", example)["evidence"], [])
        for changed in (b"# moved\n" + code, code.replace(b"clamp", b"other"),
                        code.replace(b"> 0", b"> 1")):
            self.assertEqual(compare_python(code, changed)["evidence"], [])
        self.assertEqual(compare_python(b"", code, test_file=True)["evidence"], [])

    def test_new_fastapi_router_with_alias(self):
        base = b"from fastapi import APIRouter as Router\napi = Router()\n"
        code = base + b"@api.get('/internal')\nasync def private_name():\n    return {'ok': True}"
        self.assertEqual(compare_python(base, code)["evidence"],
                         [dict(skill="fastapi", kind="route", line=3)])
        for previous in (code, code.replace(b"private_name", b"old_name"),
                         code.replace(b"True", b"False"), code.replace(b"'/internal'", b"'/old'")):
            self.assertEqual(compare_python(previous, code)["evidence"], [])

    def test_flask_module_alias_and_import_only_change(self):
        code = (b"import flask as f\napp = f.Flask(__name__)\n"
                b"@app.route('/hello')\ndef hello():\n    return 'hello'")
        self.assertEqual(compare_python(b"", code)["evidence"],
                         [dict(skill="flask", kind="route", line=3)])
        self.assertEqual(compare_python(code.split(b"\n", 1)[1], code)["evidence"], [])
        self.assertEqual(compare_python(code, b"import flask")["evidence"], [])

    def test_skip_ambiguous_objects_stubs_and_unrelated_calls(self):
        prefix = b"from fastapi import FastAPI\napp = FastAPI()\n"
        route = b"@app.get('/')\ndef index():\n    return 1"
        for code in (prefix, prefix + b"app = SomethingElse()\n" + route,
                     b"import redis\napp = redis.Redis()\n" + route,
                     prefix + b"app.get('/')", prefix + route.replace(b"return 1", b"pass"),
                     prefix + route.replace(b"return 1", b"..."),
                     prefix + route.replace(b"'/'", b"unknown")):
            self.assertEqual(compare_python(b"", code)["evidence"], [])

    def test_minor_edits_and_imports(self):
        before = b"def load():\n    return 1"
        after = b'def load():\n    """Docs"""\n    import redis\n    return   1  # typo'
        self.assertEqual(compare_python(before, after)["kind"], "no_signal")
        self.assertEqual(compare_python(b"", b"import pandas")["kind"], "no_signal")

    def test_logic_and_removal(self):
        code = b"if ready:\n    fetch()"
        self.assertEqual(compare_python(b"", code), dict(
            kind="logic_added", added=2, removed=0, calls_delta=1, flow_delta=1, evidence=[]))
        self.assertEqual(compare_python(code, b"")["kind"], "removed")
        change = compare_python(b"fetch(1)", b"fetch(2)")
        self.assertEqual(change["kind"], "statements_changed")
        self.assertEqual(change["calls_delta"], 0)

    def test_invalid_input_and_no_execution(self):
        for invalid in (b"if", b"\xff", b"x"*65537):
            self.assertEqual(compare_python(invalid, b"fetch()"), {"kind": "unreadable"})
        self.assertEqual(compare_python(b"", b"raise RuntimeError()")["calls_delta"], 1)
