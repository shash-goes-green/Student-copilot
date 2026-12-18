"""Static PostgreSQL syntax inspection. Never connect to a database or retain query text."""
from collections import Counter
from hashlib import sha256
import json

from pglast import parser

MAX_SQL_BYTES = 65536
AGGREGATES = {"count", "sum", "avg", "min", "max"}
POSTGRES = {"jsonb_agg", "jsonb_object_agg", "jsonb_build_object", "jsonb_build_array",
            "jsonb_array_elements", "jsonb_each", "jsonb_extract_path"}


def sql_source(path):
    parts = path.lower().split("/")
    return (parts[-1].endswith(".sql") and not parts[-1].startswith(("test_", "dump", "backup"))
            and not parts[-1].endswith(("_test.sql", ".generated.sql"))
            and not set(parts) & {"test", "tests", "fixtures", "dumps", "backups", "generated"})


def normalize(node):
    # Ignore formatting, positions and literal-only edits when comparing revisions.
    if isinstance(node, list):
        return [normalize(value) for value in node]
    if isinstance(node, dict):
        if "A_Const" in node:
            return {"A_Const": True}
        return {key: normalize(value) for key, value in node.items() if key != "location"}
    return node


def nodes(value):
    if isinstance(value, list):
        for child in value:
            yield from nodes(child)
    elif isinstance(value, dict):
        yield value
        for child in value.values():
            yield from nodes(child)


def features(query):
    if not query.get("fromClause") or not query.get("targetList"):
        return []
    found = set()
    for node in nodes(query):
        if "JoinExpr" in node:
            found.add("join")
        if "whereClause" in node and any("ColumnRef" in n for n in nodes(node["whereClause"])):
            found.add("filter")
        if "groupClause" in node or "havingClause" in node:
            found.add("grouping")
        if any(node.get("distinctClause", [])):
            found.add("DISTINCT ON")
        if "FuncCall" in node:
            parts = [part["String"]["sval"] for part in node["FuncCall"]["funcname"]]
            if parts[:-1] not in ([], ["pg_catalog"]):
                continue
            if parts[-1] in AGGREGATES:
                found.add("aggregate")
            if parts[-1] in POSTGRES:
                found.add("JSONB")
    return sorted(found)


def statements(body):
    if len(body) > MAX_SQL_BYTES or b"\0" in body:
        raise ValueError("Unsupported SQL input")
    text = body.decode("utf-8-sig")
    raw = text.encode()
    for entry in json.loads(parser.parse_sql_json(text))["stmts"]:
        query = entry["stmt"].get("SelectStmt")
        if not query:
            continue
        line = raw.count(b"\n", 0, entry.get("stmt_location", 0)) + 1
        key = sha256(json.dumps(normalize(query), sort_keys=True).encode()).hexdigest()
        yield line, key, features(query)


ERRORS = (parser.ParseError, ValueError, RecursionError, OverflowError, KeyError)


def inspect_sql(body):
    try:
        return list(statements(body))
    except ERRORS:
        return None


def findings(rows):
    lines = Counter(line for line, _, _ in rows)
    for line, key, clues in rows:
        # A line citation must unambiguously identify a single query.
        if lines[line] != 1 or not clues:
            continue
        yield "sql", line, key, clues
        dialect = [clue for clue in clues if clue in ("DISTINCT ON", "JSONB")]
        if dialect:
            yield "postgresql", line, key, dialect


def sql_inventory(path, body):
    return {(skill, line): sha256(f"{path}\0{skill}\0{key}".encode()).hexdigest()
            for skill, line, key, _ in findings(inspect_sql(body) or [])}


def compare_sql(before, after):
    old, new = inspect_sql(before), inspect_sql(after)
    if old is None or new is None:
        return {"kind": "unreadable"}
    previous = {key for _, key, _ in old}
    current = {key for _, key, _ in new}
    evidence = []
    # A replacement could be a small edit to a teammate's query.
    if previous <= current:
        seen = set()
        for skill, line, key, clues in findings(new):
            if key not in previous and (skill, key) not in seen:
                evidence.append(dict(skill=skill, kind="query", line=line, features=clues))
                seen.add((skill, key))
            if len(evidence) >= 16:
                break
    return dict(kind="sql_compared", added=len(current - previous), removed=len(previous - current),
                evidence=evidence)
