"""Conservative evidence from top-level Python functions, without execution."""
import ast
from collections import Counter
from hashlib import sha256

from route_tests import target


def body_key(node):
    # Ignore location, comments, docstrings and the function name when detecting copies.
    statements = [ast.dump(stmt) for stmt in node.body
                  if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant))]
    return sha256("\n".join(statements).encode("utf-8", "surrogatepass")).hexdigest()


def functions(tree):
    names = Counter()
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names[stmt.name] += 1
        elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
            names.update(item.asname or item.name.split(".")[0] for item in stmt.names)
        else:
            names.update(n.id for n in ast.walk(stmt) if isinstance(n, ast.Name)
                         and isinstance(n.ctx, (ast.Store, ast.Del)))
    for node in tree.body:
        if (not isinstance(node, ast.FunctionDef) or names[node.name] != 1 or
                node.name.startswith("test_") or node.decorator_list):
            continue
        args = {a.arg for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs}
        if not args:
            continue
        nodes = [n for stmt in node.body for n in ast.walk(stmt)]
        if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                              ast.Yield, ast.YieldFrom)) for n in nodes):
            continue
        if not any(isinstance(n, (ast.If, ast.IfExp, ast.For, ast.While, ast.Match, ast.comprehension))
                   for n in nodes):
            continue
        if not any(isinstance(n, ast.Name) and n.id in args and isinstance(n.ctx, ast.Load) for n in nodes):
            continue
        if any(isinstance(n, ast.Return) and n.value is not None for n in nodes):
            yield node, body_key(node)


def additions(before, after):
    earlier = [n for n in ast.walk(before) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    names = {n.name for n in earlier}
    seen = {body_key(n) for n in earlier}
    found = []
    for node, key in functions(after):
        if node.name not in names and key not in seen:
            found.append(dict(skill="python", kind="function", line=node.lineno))
            seen.add(key)
        if len(found) == 8:
            break
    return found


def index_functions(path, tree, fingerprints, targets):
    for node, key in functions(tree):
        fingerprint = target(path, node.name, "python", "function", key)
        fingerprints["python", node.lineno] = fingerprint
        if targets is not None:
            targets[target(path, node.name, "python", "function", "")] = fingerprint
