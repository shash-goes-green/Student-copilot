"""Conservative, file-local evidence of new Python route registrations."""
import ast
from collections import Counter


CONSTRUCTORS = {
    "fastapi.FastAPI": "fastapi", "fastapi.APIRouter": "fastapi",
    "flask.Flask": "flask", "flask.Blueprint": "flask",
}
METHODS = {"get", "post", "put", "delete", "patch"}
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
MAX_FINDINGS = 8


def route_key(decorator):
    if not (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
            and isinstance(decorator.func.value, ast.Name) and decorator.args):
        return None
    path = decorator.args[0]
    if isinstance(path, ast.Constant) and isinstance(path.value, str) and path.value.startswith("/"):
        return decorator.func.attr, path.value
    return None


def bindings(tree):
    """Reject ambiguous names instead of guessing which object a decorator uses."""
    counts = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            counts[node.id] += 1
        elif isinstance(node, ast.alias):
            counts[node.asname or node.name.split(".")[0]] += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            counts[node.name] += 1
    return counts


def route_evidence(before, after, *, inventory=None, targets=None):
    # Ignore reformatting, handler renames and unchanged routes even if only
    # this commit added the library import. Keep paths and names in memory.
    old_routes = {route_key(d) for fn in before.body if isinstance(fn, FUNCTIONS)
                  for d in fn.decorator_list}
    old_functions = {fn.name for fn in before.body if isinstance(fn, FUNCTIONS)}
    counts = bindings(after)
    if counts["*"]:
        return []
    imports, apps, findings = {}, {}, []
    for node in after.body:
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name in ("fastapi", "flask"):
                    imports[item.asname or item.name] = item.name
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module in ("fastapi", "flask"):
            for item in node.names:
                imports[item.asname or item.name] = node.module + "." + item.name
        elif (isinstance(node, ast.Assign) and len(node.targets) == 1
              and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Call)):
            constructor = node.value.func
            if isinstance(constructor, ast.Name):
                base, suffix = constructor.id, ""
            elif isinstance(constructor, ast.Attribute) and isinstance(constructor.value, ast.Name):
                base, suffix = constructor.value.id, "." + constructor.attr
            else:
                continue
            if counts[base] != 1:
                continue
            qualified = imports.get(base, "") + suffix
            if qualified in CONSTRUCTORS:
                apps[node.targets[0].id] = qualified
        elif isinstance(node, FUNCTIONS) and node.name not in old_functions:
            if not any(isinstance(stmt, ast.Return) and stmt.value is not None
                       and not (isinstance(stmt.value, ast.Constant) and stmt.value.value is Ellipsis)
                       for stmt in node.body):
                continue
            for decorator in node.decorator_list:
                key = route_key(decorator)
                if not key or key in old_routes:
                    continue
                name = decorator.func.value.id
                skill = CONSTRUCTORS.get(apps.get(name))
                if not skill or counts[name] != 1:
                    continue
                if key[0] in METHODS or (skill == "flask" and key[0] == "route"):
                    if inventory is not None:
                        inventory[skill, decorator.lineno] = key
                        # A blueprint or router may have a prefix we cannot resolve here.
                        if targets is not None and apps[name] in ("fastapi.FastAPI", "flask.Flask"):
                            method = key[0]
                            if method != "route" or not decorator.keywords:
                                targets[skill, decorator.lineno] = (
                                    name, "get" if method == "route" else method, key[1])
                    else:
                        findings.append(dict(skill=skill, kind="route", line=decorator.lineno))
                    old_routes.add(key)
                    if len(findings) == MAX_FINDINGS:
                        return findings
    return findings
