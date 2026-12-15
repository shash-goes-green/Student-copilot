"""Controlled GitHub fixtures for project analysis."""
import hashlib
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from analysis import analyze, compare_sources, detect, read_blob, MAX_BYTES, SAMPLE


class AnalysisTest(unittest.TestCase):
    def test_sample_shift_does_not_imply_removal(self):
        files = {f"{n}.py": str(n)*40 for n in range(SAMPLE+1)}
        entries = [dict(path=p, size=12) for p in files]
        with patch("analysis.read_blob", return_value=b"import flask"):
            old = analyze(None, "", dict(list(files.items())[1:]), entries, {})
            new = analyze(None, "", files, entries, old)
        self.assertEqual(compare_sources(old["sources"], new["sources"], files), [
            dict(path="0.py", status="detected", technologies=["Flask"]),
            dict(path=f"{SAMPLE}.py", status="unchecked", technologies=["Flask"]),
        ])
        self.assertEqual(compare_sources(new["sources"], new["sources"], files), [])

    def test_dependencies(self):
        self.assertEqual(detect("requirements.txt", b"# flask\nFastAPI[all]>=1\n-r other.txt\ncelery[redis]"),
                         ["Celery", "FastAPI"])
        self.assertEqual(detect("package.json", b'{"scripts":{"start":"next"},"dependencies":{"react":"18"},'
                         b'"devDependencies":{"vite":"5"}}'), ["React", "Vite"])
        self.assertEqual(detect("pyproject.toml", b'[project]\ndependencies=["Django>=4"]\n'
                         b'[tool.poetry.dependencies]\npandas="*"'), ["Django", "pandas"])

    def test_imports_are_parsed_and_never_run(self):
        code = b'raise RuntimeError("never execute")\nfrom fastapi.routing import APIRouter\nimport pandas as pd\n# import numpy\nfrom .flask import x'
        self.assertEqual(detect("app.py", code), ["FastAPI", "pandas"])
        for name, data in [("bad.py", b"import"), ("package.json", b"{"),
                           ("data.py", b"\x00"), ("bad.py", b"\xff"), ("big.py", b"x"*(MAX_BYTES+1))]:
            self.assertIsNone(detect(name, data))

    def test_skip_paths_limit_and_prioritize(self):
        paths = [".env", "config/secrets.py", "vendor/cli.py", "src/generated/a.py", "credentials.py",
                 "dist/index.js", "build/package.json", "secret.key", "huge.py", "photo.png"]
        paths += ["src/file%d.py" % i for i in range(10)] + ["web/package.json", "web/app.tsx"]
        files = {path: "a"*40 for path in paths}
        entries = [dict(path=p, size=MAX_BYTES+1 if p == "huge.py" else 100) for p in files]
        with patch("analysis.read_blob", return_value=b"{}") as fetch:
            result = analyze(None, "", files, entries, {})
        self.assertEqual(fetch.call_count, SAMPLE)
        self.assertEqual(result["sources"][0]["path"], "web/package.json")
        self.assertEqual(result["languages"], {"Python": 11, "TypeScript": 1})
        self.assertEqual(result["skipped"], 12-SAMPLE)
        self.assertTrue(all(r["path"].startswith(("src/file", "web/")) for r in result["sources"]))

    def test_stream_checks_body_against_git_identifier(self):
        data = b"import pandas"
        digest = hashlib.sha1(b"blob 13\0" + data, usedforsecurity=False).hexdigest()
        user = SimpleNamespace(id=7)
        for body in [data, b"x"*13, b"x"*14]:
            response = httpx.Response(200, stream=httpx.ByteStream(body),
                                      request=httpx.Request("GET", "https://api.github.com/"))
            with patch("analysis.httpx.stream") as stream:
                stream.return_value.__enter__.return_value = response
                if body == data:
                    self.assertEqual(read_blob(user, "/repos/student/demo", digest, 13), data)
                else:
                    with self.assertRaises(HTTPException):
                        read_blob(user, "/repos/student/demo", digest, 13)
                self.assertTrue(stream.call_args.args[1].endswith("/git/blobs/" + digest))
