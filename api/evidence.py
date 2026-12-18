"""Match saved citations to the current implementation without saving source text."""
import ast
import hashlib
from uuid import uuid4

from database import Evidence
from python_evidence import index_functions
from sql_evidence import sql_inventory, sql_source
from route_evidence import route_evidence
from route_tests import is_test, target


def inventory(path, body, targets=None):
    if sql_source(path):
        return sql_inventory(path, body)
    if is_test(path):
        return {}
    routes, apps = {}, {}
    tree = ast.parse(body.decode("utf-8-sig"))
    route_evidence(ast.Module(body=[], type_ignores=[]), tree,
                   inventory=routes, targets=apps)
    fingerprints = {(skill, line): hashlib.sha256(
        "\0".join((path, skill, method, pattern)).encode("utf-8", "surrogatepass")
    ).hexdigest() for (skill, line), (method, pattern) in routes.items()}
    if targets is not None:
        for (skill, line), (name, method, pattern) in apps.items():
            targets[target(path, name, skill, method, pattern)] = fingerprints[skill, line]
    try:
        index_functions(path, tree, fingerprints, targets)
    except RecursionError:
        # A deeply nested expression can parse but exceed the AST serializer's limit.
        pass
    return fingerprints


def reconcile(db, repo, prepared):
    """Run under the repository lock, in the same transaction as its report."""
    inventories, legacy = prepared
    existing = {row.fingerprint for row in repo.evidence}
    for row in repo.evidence:
        blob = repo.file_index.get(row.path)
        if blob is None:
            db.delete(row)
        elif row.path in inventories and blob != row.verified_blob:
            if row.fingerprint in inventories[row.path].values():
                row.verified_blob = blob
            else:
                db.delete(row)

    candidates = list(legacy)
    candidates.extend((entry, inventories.get(entry["path"], {}), repo.file_index[entry["path"]])
                      for entry in repo.analysis["file_history"])
    for entry, routes, verified in candidates:
        if entry["status"] != "self":
            continue
        path = entry["path"]
        for item in entry.get("change", {}).get("evidence", []):
            fingerprint = routes.get((item["skill"], item["line"]))
            if fingerprint and fingerprint not in existing:
                if path in inventories:
                    if fingerprint not in inventories[path].values():
                        continue
                    verified = repo.file_index[path]
                db.add(Evidence(id=uuid4(), repo_id=repo.id, path=path, skill=item["skill"],
                                fingerprint=fingerprint, verified_blob=verified,
                                sha=entry["sha"], line=item["line"]))
                existing.add(fingerprint)


def saved_implementations(repo, *, include_excluded=False):
    kinds = {"python": "function", "sql": "query", "postgresql": "query"}
    return [dict(id=row.id, skill=row.skill, kind=kinds.get(row.skill, "route"),
                 path=row.path, sha=row.sha, line=row.line)
            for row in repo.evidence if (include_excluded or not row.excluded) and not is_test(row.path)
            and (repo.file_index or {}).get(row.path) == row.verified_blob]
