"""Compare Python structure without running or retaining student code."""
import ast
from collections import Counter

from analysis import MAX_BYTES
from python_evidence import additions
from route_evidence import route_evidence
from route_tests import new_assertions


def structure(data):
    if len(data) > MAX_BYTES:
        raise ValueError("Source exceeds sample limit")
    tree = ast.parse(data.decode("utf-8-sig"))
    # Inspect each block once. Nested statements are counted separately so a
    # comment or local import cannot make an entire enclosing function look new.
    statements = Counter()
    signals = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            signals["calls"] += 1
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Match, ast.Try,
                             ast.TryStar, ast.IfExp, ast.comprehension)):
            signals["control_flow"] += 1
        if not isinstance(node, ast.stmt) or isinstance(node, (ast.Import, ast.ImportFrom, ast.Pass)):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        # Exclude child suites, but include the condition, arguments and decorators.
        fields = []
        for field, value in ast.iter_fields(node):
            if field in {"body", "orelse", "finalbody", "handlers", "cases"}:
                continue
            items = value if isinstance(value, list) else [value]
            fields.append(tuple(ast.dump(v) if isinstance(v, ast.AST) else v for v in items))
        statements[(type(node), *fields)] += 1
    return statements, signals, tree


def compare_python(before, after, *, test_file=False):
    """Count statement differences as observations, never as a skill score."""
    try:
        old, previous, old_tree = structure(before)
        new, current, new_tree = structure(after)
        evidence = [] if test_file else route_evidence(old_tree, new_tree) + additions(old_tree, new_tree)
        checks = new_assertions(old_tree, new_tree) if test_file else []
    except (ValueError, SyntaxError, RecursionError, OverflowError):
        return {"kind": "unreadable"}
    added = (new - old).total()
    removed = (old - new).total()
    calls = current["calls"] - previous["calls"]
    flow = current["control_flow"] - previous["control_flow"]
    if calls > 0 or flow > 0:
        kind = "logic_added"
    elif added:
        kind = "statements_changed"
    elif removed or calls < 0 or flow < 0:
        kind = "removed"
    else:
        kind = "no_signal"
    result = dict(kind=kind, added=added, removed=removed, calls_delta=calls, flow_delta=flow,
                  evidence=evidence)
    if test_file:
        result["_checks"] = checks
    return result
