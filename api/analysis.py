"""Extract project-level indicators without executing or retaining repository content."""
import ast
from collections import Counter
import hashlib
import json
import re
import tomllib

import httpx
from fastapi import HTTPException

from identity import limit
from route_tests import is_test
from sql_evidence import findings, inspect_sql, sql_source

VERSION = 1
MAX_BYTES = 64 * 1024
SAMPLE = 6
LANGUAGES = {
    "py": "Python", "js": "JavaScript", "mjs": "JavaScript", "jsx": "JavaScript",
    "ts": "TypeScript", "tsx": "TypeScript", "java": "Java", "kt": "Kotlin",
    "go": "Go", "rs": "Rust", "cpp": "C++", "c": "C", "cs": "C#", "rb": "Ruby",
    "php": "PHP", "sql": "SQL", "html": "HTML", "css": "CSS", "swift": "Swift",
    "dart": "Dart", "vue": "Vue", "sh": "Shell",
}
PYTHON = {
    "fastapi": "FastAPI", "django": "Django", "flask": "Flask", "sqlalchemy": "SQLAlchemy",
    "celery": "Celery", "redis": "Redis", "alembic": "Alembic", "httpx": "HTTPX",
    "pydantic": "Pydantic", "psycopg": "Psycopg", "numpy": "NumPy", "pandas": "pandas",
    "torch": "PyTorch", "tensorflow": "TensorFlow", "scikit-learn": "scikit-learn",
    "pytest": "pytest", "streamlit": "Streamlit", "requests": "Requests",
}
NODE = {
    "next": "Next.js", "react": "React", "vue": "Vue", "express": "Express",
    "typescript": "TypeScript", "tailwindcss": "Tailwind CSS", "vite": "Vite",
    "mongoose": "Mongoose", "prisma": "Prisma", "@angular/core": "Angular",
    "jest": "Jest", "react-native": "React Native", "svelte": "Svelte",
}
MANIFESTS = {"requirements.txt", "package.json", "pyproject.toml"}
IGNORED = {"generated", "third_party", "third-party", "deps", "env", "out", "site-packages",
           "node_modules", "vendor", "dist", "build", "target", "coverage", "secrets"}
SENSITIVE = re.compile(r"(^|[._-])(secrets?|credentials?|passwords?|tokens?|private|keys?)([._-]|$)")


def eligible(path):
    parts = path.lower().split("/")
    return (len(path) <= 300 and "\\" not in path and path.isprintable()
            and not any(not p or p.startswith(".") or p in IGNORED or SENSITIVE.search(p)
                        for p in parts)
            and not parts[-1].endswith((".min.js", ".generated.ts", "_pb2.py", ".d.ts", ".gen.py")))


def read_blob(user, root, digest, size=None):
    """Stream only a pinned Git blob. No redirects or repository-supplied URLs."""
    # Cached reports may lack a byte count. The Git hash still binds size and content.
    limit(("blobs", user.id), 5 * SAMPLE)
    headers = {"Accept": "application/vnd.github.raw+json", "User-Agent": "Student-Workspace",
               "X-GitHub-Api-Version": "2026-03-10", "Accept-Encoding": "identity"}
    try:
        with httpx.stream("GET", "https://api.github.com" + root + "/git/blobs/" + digest,
                          headers=headers, timeout=6, follow_redirects=False) as response:
            if response.status_code == 429 or (response.status_code == 403 and
                    ("retry-after" in response.headers or response.headers.get("x-ratelimit-remaining") == "0")):
                retry = response.headers.get("retry-after", "60")
                raise HTTPException(429, "GitHub limit", headers={"Retry-After":
                    retry if re.fullmatch(r"[0-9]{1,5}", retry) else "60"})
            if response.status_code in (403, 404) or response.is_redirect:
                raise HTTPException(404, "File unavailable")
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_raw(chunk_size=8192):
                if len(data) + len(chunk) > (MAX_BYTES if size is None else min(size, MAX_BYTES)):
                    raise HTTPException(502, "Unexpected file size")
                data.extend(chunk)
    except httpx.HTTPError:
        raise HTTPException(502, "GitHub read failed") from None
    actual = hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
    if (size is not None and len(data) != size) or actual != digest:
        raise HTTPException(502, "Invalid file revision")
    return bytes(data)


def python_packages(lines):
    found = set()
    for line in lines:
        if isinstance(line, str):
            match = re.match(r"\s*([A-Za-z0-9_.-]+)(?=\s|\[|[=<>!~;@]|$)", line)
            if match:
                key = match[1].lower().replace("_", "-")
                if key in PYTHON:
                    found.add(PYTHON[key])
    return found


def detect(filename, data):
    """Return catalog labels only. Unreadable input gets no inferred technologies."""
    if b"\0" in data or len(data) > MAX_BYTES:
        return None
    if sql_source(filename):
        rows = inspect_sql(data)
        if rows is None:
            return None
        labels = {"sql": "SQL", "postgresql": "PostgreSQL"}
        return sorted({labels[skill] for skill, *_ in findings(rows)})
    try:
        text = data.decode("utf-8-sig")
        if filename == "requirements.txt":
            return sorted(python_packages(text.splitlines()))
        if filename == "pyproject.toml":
            config = tomllib.loads(text)
            names = config.get("project", {}).get("dependencies", [])
            poetry = config.get("tool", {}).get("poetry", {}).get("dependencies", {})
            if not isinstance(names, list) or not isinstance(poetry, dict):
                return None
            return sorted(python_packages([*names, *poetry]))
        if filename == "package.json":
            package = json.loads(text)
            keys = set()
            for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                deps = package.get(section, {})
                if not isinstance(deps, dict):
                    return None
                keys.update(deps)
            return sorted({NODE[key] for key in keys if key in NODE})
        if filename.endswith(".py"):
            imports = set()
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Import):
                    imports.update(item.name.split(".")[0] for item in node.names)
                elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                    imports.add(node.module.split(".")[0])
            catalog = {**PYTHON, "sklearn": "scikit-learn"}
            return sorted({catalog[name] for name in imports if name in catalog})
    except (ValueError, SyntaxError, TypeError, AttributeError, RecursionError, OverflowError):
        return None
    return None


def compare_sources(previous, current, files):
    """Compare observations per path. An unsampled file cannot prove removal."""
    before = {s["path"]: set(s["technologies"]) for s in previous}
    after = {s["path"]: set(s["technologies"]) for s in current}
    changes = []
    for path in sorted(before.keys() | after.keys()):
        old = before.get(path, set())
        new = after.get(path, set())
        if new - old:
            changes.append(dict(path=path, status="detected", technologies=sorted(new - old)))
        if old - new:
            if path not in files:
                status = "path_removed"
            elif path not in after:
                status = "unchecked"
            else:
                status = "no_longer_detected"
            changes.append(dict(path=path, status=status, technologies=sorted(old - new)))
    return changes


def analyze(user, root, files, entries, previous, *, current_bodies=None):
    sizes = {e["path"]: e.get("size") for e in entries if e.get("path") in files}
    languages = Counter()
    candidates = []
    for path in files:
        if not eligible(path):
            continue
        name = path.rsplit("/", 1)[-1].lower()
        language = LANGUAGES.get(name.rpartition(".")[2]) if "." in name else None
        if language:
            languages[language] += 1
        if name in MANIFESTS or name.endswith(".py") or sql_source(path):
            candidates.append((name not in MANIFESTS, path.count("/"), path, name))
    cache = {row["path"]: row for row in previous.get("sources", [])}
    sources = []
    checked = 0
    ordered = sorted(candidates)
    # Reserve room for a test alongside implementation when both are available.
    for predicate in (is_test, lambda p: p.endswith(".py") and not is_test(p), sql_source):
        choice = next((item for item in ordered if predicate(item[2])
                       and type(sizes.get(item[2])) is int and 0 < sizes[item[2]] <= MAX_BYTES), None)
        if choice and ordered.index(choice) >= SAMPLE:
            ordered.remove(choice)
            ordered.insert(SAMPLE - 3, choice)
    for _, _, path, name in ordered:
        size = sizes.get(path)
        if type(size) is not int or not 0 < size <= MAX_BYTES:
            continue
        if checked >= SAMPLE:
            break
        checked += 1
        digest = files[path]
        if cache.get(path, {}).get("sha") == digest:
            sources.append(cache[path])
            continue
        body = read_blob(user, root, digest, size)
        labels = detect(name, body)
        if current_bodies is not None and labels is not None and name.endswith((".py", ".sql")):
            current_bodies[path] = body
        if labels is not None:
            sources.append(dict(path=path, sha=digest, technologies=labels,
                                kind="dependency" if name in MANIFESTS else "query" if sql_source(path) else "import"))
    return dict(version=VERSION, languages=dict(sorted(languages.items())), sources=sources,
                skipped=len(candidates)-len(sources))
