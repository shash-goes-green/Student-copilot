"""Static checks for an imported application, a request and a status assertion."""
import ast
import hashlib
from collections import Counter

from route_evidence import METHODS


def is_test(path):
    name = path.rsplit("/", 1)[-1]
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def target(path, app, skill, method, pattern):
    # Keep application names and URL literals out of stored reports.
    return hashlib.sha256("\0".join((path, app, skill, method, pattern))
                          .encode("utf-8", "surrogatepass")).hexdigest()


def client(call, imports):
    if not isinstance(call, ast.Call):
        return None
    fn = call.func
    if (isinstance(fn, ast.Name) and imports.get(fn.id) == ("fastapi.testclient", "TestClient")
            and len(call.args) == 1 and isinstance(call.args[0], ast.Name)):
        app, skill = call.args[0].id, "fastapi"
    elif (isinstance(fn, ast.Attribute) and fn.attr == "test_client"
          and isinstance(fn.value, ast.Name) and not call.args):
        app, skill = fn.value.id, "flask"
    else:
        return None
    if app in imports:
        module, name = imports[app]
        return module.replace(".", "/") + ".py", name, skill


def request_key(call, clients):
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
        return None
    fn = call.func
    if not (isinstance(fn.value, ast.Name) and fn.value.id in clients and fn.attr in METHODS
            and call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str)):
        return None
    return target(*clients[fn.value.id], fn.attr, call.args[0].value)


def assertion_key(expr, clients, responses):
    if not (isinstance(expr, ast.Compare) and len(expr.ops) == 1 and isinstance(expr.ops[0], ast.Eq)):
        return None
    status, expected = expr.left, expr.comparators[0]
    if not (isinstance(status, ast.Attribute) and status.attr == "status_code"
            and isinstance(expected, ast.Constant) and type(expected.value) is int
            and 100 <= expected.value <= 599):
        return None
    if isinstance(status.value, ast.Name):
        return responses.get(status.value.id)
    return request_key(status.value, clients)


def function_assertion(expr, imports):
    """Accept a direct call compared with a literal in a new test."""
    if not (isinstance(expr, ast.Compare) and len(expr.ops) == 1 and isinstance(expr.ops[0], ast.Eq)
            and isinstance(expr.comparators[0], ast.Constant)):
        return None
    call = expr.left
    if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id in imports
            and (call.args or call.keywords)):
        module, name = imports[call.func.id]
        return target(module.replace(".", "/") + ".py", name, "python", "function", "")


def assertions(tree):
    # Rebinding the client or imported app at module scope makes attribution ambiguous.
    names = Counter()
    for node in tree.body:
        if isinstance(node, (ast.ImportFrom, ast.Import)):
            names.update(item.asname or item.name.split(".")[0] for item in node.names)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names[node.name] += 1
        else:
            names.update(n.id for n in ast.walk(node) if isinstance(n, ast.Name)
                         and isinstance(n.ctx, (ast.Store, ast.Del)))
    imports, clients = {}, {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and not node.level and node.module:
            for item in node.names:
                if item.name == "*":
                    return
                alias = item.asname or item.name
                if names[alias] == 1:
                    imports[alias] = node.module, item.name
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            imports.pop(name, None)
            clients.pop(name, None)
            binding = client(node.value, imports)
            if binding and names[name] == 1:
                clients[name] = binding
        elif isinstance(node, ast.FunctionDef) and node.name.startswith("test_") and not node.decorator_list:
            if (names[node.name] != 1 or node.args.args or node.args.posonlyargs or node.args.kwonlyargs
                    or node.args.vararg or node.args.kwarg):
                continue
            local, responses = clients.copy(), {}
            for stmt in node.body:
                if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                    name = stmt.targets[0].id
                    if name in imports:
                        break
                    responses[name] = request_key(stmt.value, local)
                    local.pop(name, None)
                    binding = client(stmt.value, imports)
                    if binding:
                        local[name] = binding
                elif isinstance(stmt, ast.Assert):
                    key = assertion_key(stmt.test, local, responses) or function_assertion(stmt.test, imports)
                    if key:
                        yield node.name, key, stmt.lineno
                elif not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)):
                    break


def new_assertions(before, after):
    """Only new test functions checking a previously untested target qualify."""
    names = {n.name for n in before.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    seen = {key for _, key, _ in assertions(before)}
    found = []
    for name, key, line in assertions(after):
        if name not in names and key not in seen:
            found.append(dict(target=key, line=line))
            seen.add(key)
        if len(found) >= 8:
            break
    return found
