"""Compare selected public Git trees and analyze a bounded sample of pinned files."""
import re
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from analysis import MAX_BYTES, VERSION, analyze, compare_sources, read_blob
from contributions import compare_python
from database import Repository, Task, User, get_session
from evidence import inventory, reconcile
from identity import authenticated, limit
from repositories import available, github

router = APIRouter(prefix="/api/v1")


class SyncBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    github_ids: list[Annotated[int, Field(gt=0, lt=2**63)]] = Field(min_length=1, max_length=5)


@router.post("/sync", status_code=202)
def enqueue(body: SyncBody, request: Request,
            key: str = Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_.:-]{1,128}$"),
            auth=Depends(authenticated), db: Session = Depends(get_session)):
    owner = auth[0].user_id
    ids = sorted(set(body.github_ids))
    if len(ids) != len(body.github_ids):
        raise HTTPException(422, "Duplicate projects")
    existing = sa.select(Task).where(Task.user_id == owner, Task.kind == "sync", Task.key == key)

    def replay(task):
        if sorted(map(int, task.selections)) != ids:
            raise HTTPException(409, "Request key already used for other projects")
        return {"task_id": task.id}

    previous = db.scalar(existing)
    if previous:
        return replay(previous)
    limit(("sync", owner), 10)
    limit(("sync-ip", request.client.host), 30)
    rows = db.scalars(sa.select(Repository).where(Repository.user_id == owner,
                      Repository.github_id.in_(ids))).all()
    if len(rows) != len(ids):
        raise HTTPException(404, "Choose your projects before syncing")
    # Capture the local selection IDs so removing and reselecting cancels old work.
    task = Task(id=uuid4(), user_id=owner, kind="sync", key=key,
                selections={str(r.github_id): str(r.id) for r in rows})
    db.add(task)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        previous = db.scalar(existing)
        if previous:
            return replay(previous)
        raise
    return {"task_id": task.id}


@router.get("/tasks/{task_id}")
def status(task_id: UUID, auth=Depends(authenticated), db: Session = Depends(get_session)):
    task = db.scalar(sa.select(Task).where(Task.id == task_id, Task.user_id == auth[0].user_id))
    if not task:
        raise HTTPException(404, "Task unavailable")
    return dict(state=task.state, error_code=task.error_code, result=task.result,
                attempts=task.attempts, retry_at=task.due_at if task.state == "queued" else None)


class SyncFailure(Exception):
    pass


def sha(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value):
        raise SyncFailure("invalid_response")
    return value


SKIP_DIRS = {".git", "node_modules", "vendor", "dist", "build", ".next", ".venv",
             "__pycache__", "venv", "target", "coverage", ".aws", ".ssh"}
SKIP_FILES = {"id_rsa", "id_ed25519", "credentials.json", ".npmrc", ".netrc", ".pypirc"}
SKIP_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".min.js", ".min.css", ".map", ".zip",
                 ".jar", ".exe", ".dll", ".pyc", ".png", ".jpg", ".pdf", ".mp4", ".bin")


def file_index(tree):
    if not isinstance(tree, dict) or tree.get("truncated") is not False:
        raise SyncFailure("incomplete_tree")
    entries = tree.get("tree")
    if not isinstance(entries, list) or len(entries) > 20000:
        raise SyncFailure("tree_limit")
    files = {}
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("type") not in ("tree", "blob", "commit"):
            raise SyncFailure("invalid_response")
        if entry["type"] != "blob" or entry.get("mode") == "120000":
            continue
        path = entry.get("path")
        if not isinstance(path, str) or not path or len(path) > 1024 or "\x00" in path:
            raise SyncFailure("invalid_response")
        parts = path.lower().split("/")
        if (any(p in SKIP_DIRS or p in ("", ".", "..") or p.startswith(".env") for p in parts)
                or parts[-1] in SKIP_FILES or parts[-1].endswith(SKIP_SUFFIXES)):
            continue
        files[path] = sha(entry.get("sha"))
    return files


HISTORY_LIMIT = 2


def describe_change(commits, github_id):
    """Keep only the commit reference and account relationship. Never infer ownership."""
    if not isinstance(commits, list) or not commits or not isinstance(commits[0], dict):
        return {"status": "unavailable"}
    change = commits[0]
    digest = change.get("sha")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{40}", digest):
        return {"status": "unavailable"}
    result = {"sha": digest, "status": "unknown"}
    parents = change.get("parents")
    author = change.get("author")
    if isinstance(parents, list) and len(parents) > 1:
        result["status"] = "merge"
    elif (isinstance(parents, list) and isinstance(author, dict) and author.get("type") == "User"
          and type(author.get("id")) is int and author["id"] > 0):
        result["status"] = "self" if author["id"] == github_id else "other"
    return result


def inspect_change(user, root, parents, source, bodies):
    """Only compare the same eligible path against its actual single parent."""
    path = source["path"]
    before = b""
    if parents:
        if not isinstance(parents[0], dict):
            raise SyncFailure("invalid_response")
        parent = sha(parents[0].get("sha"))
        metadata, _ = github(user, root + "/git/commits/" + parent)
        if not isinstance(metadata, dict) or metadata.get("sha") != parent or not isinstance(metadata.get("tree"), dict):
            raise SyncFailure("invalid_response")
        tree_id = sha(metadata["tree"].get("sha"))
        tree, _ = github(user, root + "/git/trees/" + tree_id, recursive="1")
        index = file_index(tree)
        if tree.get("sha") != tree_id:
            raise SyncFailure("invalid_response")
        if path not in index:
            # A rename and a genuinely new file are indistinguishable here.
            return {"kind": "no_baseline"}
        entry = next(e for e in tree["tree"] if e.get("path") == path)
        size = entry.get("size")
        if type(size) is not int or not 0 <= size <= MAX_BYTES:
            return {"kind": "unreadable"}
        before = read_blob(user, root, index[path], size)
    after = bodies.get(path)
    if after is None:
        after = read_blob(user, root, source["sha"])
        bodies[path] = after
    return compare_python(before, after)


def file_history(user, root, head, report, bodies):
    # A file can return to an earlier blob after edits. Cache history by revision only.
    sources = [s for s in report["sources"] if s["kind"] == "import" and s["technologies"]]
    cached = {row["path"]: row for row in report.get("file_history", [])}
    history = []
    blocked = False
    for source in sources[:HISTORY_LIMIT]:
        path = source["path"]
        prior = cached.get(path, {})
        summary = prior.get("change", {})
        retry = prior.get("status") == "self" and (
            summary.get("kind") in (None, "unavailable") or
            ("added" in summary and "evidence" not in summary))
        if prior and prior["status"] != "unavailable" and not retry:
            history.append(prior)
            continue
        change = dict(prior) if prior else {"status": "unavailable"}
        if not blocked:
            try:
                commits, _ = github(user, root + "/commits", sha=head, path=path, per_page=1)
                change = describe_change(commits, user.github_id)
                if change["status"] == "self":
                    try:
                        change["change"] = inspect_change(user, root, commits[0]["parents"], source, bodies)
                    except SyncFailure:
                        change["change"] = {"kind": "unavailable"}
                    except HTTPException as exc:
                        change["change"] = {"kind": "unavailable"}
                        blocked = exc.status_code == 429
            except HTTPException as exc:
                if exc.status_code not in (429, 502):
                    raise
                # Optional history must not discard an otherwise complete project report.
                blocked = True
        history.append(dict(path=path, **change))
    return history


def inspect_repo(user, repo):
    root = "/repos/" + repo.full_name
    metadata, _ = github(user, root)
    if not available(metadata, user) or metadata["id"] != repo.github_id:
        raise SyncFailure("access_changed")
    commits, _ = github(user, root + "/commits", per_page=1)
    if not commits:
        raise SyncFailure("empty_repository")
    try:
        head = sha(commits[0]["sha"])
        tree_id = sha(commits[0]["commit"]["tree"]["sha"])
    except (KeyError, TypeError, IndexError):
        raise SyncFailure("invalid_response") from None
    old = repo.file_index or {}
    prior = repo.analysis if repo.analysis and repo.analysis.get("version") == VERSION else {}
    bodies = {}
    if head == repo.head_sha and repo.file_index is not None and prior:
        files = old
        report = prior
    else:
        tree, _ = github(user, root + "/git/trees/" + tree_id, recursive="1")
        files = file_index(tree)
        if tree.get("sha") != tree_id:
            raise SyncFailure("invalid_response")
        report = analyze(user, root, files, tree["tree"], prior, current_bodies=bodies)
        if prior and repo.head_sha and repo.head_sha != head:
            report["comparison"] = dict(
                previous_sha=repo.head_sha,
                changes=compare_sources(prior["sources"], report["sources"], files),
            )
    report = {**report, "fork": metadata.get("fork") if type(metadata.get("fork")) is bool else None,
              "file_history": file_history(user, root, head, report, bodies)}
    # Day 15 reports already contain citations but lack stable route fingerprints.
    # Fetch an eligible cached blob once if its citation has never been stored.
    stored = {(row.path, row.sha, row.line) for row in repo.evidence}
    for entry in report["file_history"]:
        path = entry["path"]
        if entry["status"] == "self" and path not in bodies and any(
                (path, entry["sha"], item["line"]) not in stored
                for item in entry.get("change", {}).get("evidence", [])):
            bodies[path] = read_blob(user, root, files[path])
    inventories = {path: inventory(path, body) for path, body in bodies.items()}
    legacy = []
    if repo.head_sha != head and not prior.get("evidence_synced"):
        # The first post-upgrade sync may already contain someone else's edit.
        for entry in prior.get("file_history", []):
            path = entry["path"]
            if (entry["status"] != "self" or path not in files or path not in old
                    or not entry.get("change", {}).get("evidence")):
                continue
            routes = inventories.get(path) if old[path] == files[path] else None
            if routes is None:
                routes = inventory(path, read_blob(user, root, old[path]))
            legacy.append((entry, routes, old[path]))
    report["evidence_synced"] = True
    stats = dict(github_id=repo.github_id, head_sha=head, previous_sha=repo.head_sha,
                 files=len(files), added=len(files.keys() - old.keys()),
                 removed=len(old.keys() - files.keys()),
                 modified=sum(files[p] != old[p] for p in files.keys() & old.keys()))
    return files, stats, report, (inventories, legacy)


def process_next(db):
    """Claim one due request. A crashed worker's lease expires after five minutes."""
    now = datetime.now(timezone.utc)
    task = db.scalar(sa.select(Task).where(Task.kind == "sync",
        Task.state.in_(["queued", "running"]), Task.due_at <= now
    ).order_by(Task.due_at).limit(1).with_for_update(skip_locked=True))
    if task is None:
        return False
    if task.attempts >= 4:
        task.state, task.error_code = "failed", "worker_timeout"
        db.commit()
        return True
    task.state = "running"
    task.attempts += 1
    task.due_at = now + timedelta(minutes=5)
    task_id, attempt = task.id, task.attempts
    db.commit()
    task = db.scalar(sa.select(Task).where(Task.id == task_id, Task.attempts == attempt)
                     .with_for_update())
    if not task:
        return False
    try:
        user = db.get(User, task.user_id)
        updates = {}
        for github_id, selection in task.selections.items():
            repo = db.scalar(sa.select(Repository).where(Repository.user_id == task.user_id,
                Repository.id == UUID(selection), Repository.github_id == int(github_id)))
            if not repo:
                raise SyncFailure("selection_removed")
            updates[repo.id] = inspect_repo(user, repo)

        # Lock and re-read the selections after network I/O. A failure leaves all old indexes intact.
        rows = db.scalars(sa.select(Repository).where(Repository.user_id == task.user_id,
            Repository.id.in_(updates)).order_by(Repository.id).with_for_update()
            .execution_options(populate_existing=True)).all()
        if len(rows) != len(updates):
            raise SyncFailure("selection_removed")
        if any(r.head_sha != updates[r.id][1]["previous_sha"] for r in rows):
            raise SyncFailure("newer_sync")
        checked = datetime.now(timezone.utc)
        for row in rows:
            row.file_index, stats, row.analysis, prepared = updates[row.id]
            reconcile(db, row, prepared)
            row.head_sha = stats["head_sha"]
            row.synced_at = checked
        task.result = [dict(stats, synced_at=checked.isoformat()) for _, stats, _, _ in updates.values()]
        task.state, task.error_code = "succeeded", None
    except SyncFailure as exc:
        task.state, task.error_code = "failed", str(exc)
    except HTTPException as exc:
        task.error_code = {404: "access_changed", 429: "rate_limit", 409: "empty_repository"}.get(
            exc.status_code, "github_error")
        if exc.status_code in (429, 502) and attempt <= 3:
            seconds = max(2 ** attempt, int((exc.headers or {}).get("Retry-After", 0)))
            task.state = "queued"
            task.due_at = datetime.now(timezone.utc) + timedelta(seconds=min(seconds, 86400))
        else:
            task.state = "failed"
    db.commit()
    return True
