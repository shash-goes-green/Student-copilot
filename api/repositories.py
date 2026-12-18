"""Public GitHub discovery and explicit per-student selection. No file access."""
import re
from uuid import UUID, uuid4

import httpx
import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from database import Repository, User, get_session
from evidence import saved_implementations
from identity import authenticated, limit as throttle

router = APIRouter(prefix="/api/v1/repos")


def github(user, endpoint, **params):
    throttle(("repos", user.id), 30)
    try:
        result = httpx.get("https://api.github.com" + endpoint, params=params, timeout=8,
                           headers={"Accept": "application/vnd.github+json",
                                    "User-Agent": "Student-Workspace",
                                    "X-GitHub-Api-Version": "2026-03-10"})
        if result.status_code == 429 or (result.status_code == 403 and (
                result.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in result.headers)):
            retry = result.headers.get("retry-after", "60")
            raise HTTPException(429, "GitHub request limit reached",
                                headers={"Retry-After": retry if retry.isdigit() else "60"})
        if result.status_code == 409 and endpoint.endswith("/commits"):
            raise HTTPException(409, "Repository has no commits")
        if result.status_code in (301, 302, 403, 404):
            raise HTTPException(404, "Public repository or account unavailable")
        return result.raise_for_status().json(), "next" in result.links
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "GitHub is unavailable") from None


def available(item, user):
    return (isinstance(item, dict) and item.get("private") is False
            and item.get("visibility", "public") == "public"
            and isinstance(item.get("owner"), dict) and item["owner"].get("id") == user.github_id
            and type(item.get("id")) is int and 0 < item["id"] < 2**63
            and isinstance(item.get("full_name"), str)
            and re.fullmatch(re.escape(user.login) + r"/[A-Za-z0-9_.-]{1,100}",
                             item["full_name"], re.IGNORECASE))


def summary(github_id, full_name, saved):
    analysis = saved.analysis if saved else None
    if analysis:
        internal = {"evidence_synced", "_test_links", "_python_checked", "_sql_checked"}
        analysis = {k: v for k, v in analysis.items() if k not in internal}
        if "file_history" in analysis:
            analysis["file_history"] = [
                {**entry, "change": {k: v for k, v in entry["change"].items() if k != "_checks"}}
                if "change" in entry else entry for entry in analysis["file_history"]]
    return dict(id=saved.id if saved else None, github_id=github_id, full_name=full_name,
                selected=saved is not None, head_sha=saved.head_sha if saved else None,
                synced_at=saved.synced_at if saved else None,
                analysis=analysis,
                saved_evidence=saved_implementations(saved) if saved else [])


@router.get("")
def repositories(cursor: int = Query(1, ge=1, le=1000000), limit: int = Query(20, ge=1, le=100),
                 selected: bool = False, auth=Depends(authenticated), db: Session = Depends(get_session)):
    user = db.get(User, auth[0].user_id)
    query = sa.select(Repository).where(Repository.user_id == user.id)
    if selected:
        rows = db.scalars(query.order_by(Repository.github_id).offset((cursor-1)*limit).limit(limit+1)).all()
        items = [summary(row.github_id, row.full_name, row) for row in rows[:limit]]
        more = len(rows) > limit
    else:
        data, more = github(user, f"/users/{user.login}/repos", type="owner", sort="full_name",
                            direction="asc", per_page=limit, page=cursor)
        if not isinstance(data, list):
            raise HTTPException(502, "Unexpected GitHub response")
        public = [item for item in data if available(item, user)]
        ids = [item["id"] for item in public]
        saved = {r.github_id: r for r in db.scalars(query.where(Repository.github_id.in_(ids)))}
        items = [summary(i["id"], i["full_name"], saved.get(i["id"])) for i in public]
    return {"items": items, "next_cursor": cursor+1 if more else None}


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,100}$")


@router.put("/{github_id}")
def select_repo(selection: Selection, github_id: int = Path(gt=0, lt=2**63),
                auth=Depends(authenticated), db: Session = Depends(get_session)):
    user = db.get(User, auth[0].user_id)
    if selection.name in (".", ".."):
        raise HTTPException(422, "Invalid repository name")
    item, _ = github(user, f"/repos/{user.login}/{selection.name}")
    if not available(item, user) or item["id"] != github_id:
        raise HTTPException(404, "Public repository unavailable")
    # Concurrent clicks must resolve to the same local selection.
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    statement = insert(Repository).values(id=uuid4(), user_id=user.id,
        github_id=github_id, full_name=item["full_name"])
    row = db.scalar(statement.on_conflict_do_update(
        index_elements=["user_id", "github_id"], set_={"full_name": item["full_name"]}
    ).returning(Repository), execution_options={"populate_existing": True})
    result = summary(github_id, row.full_name, row)
    db.commit()
    return result


@router.delete("/{repo_id}", status_code=204)
def disconnect(repo_id: UUID, auth=Depends(authenticated), db: Session = Depends(get_session)):
    result = db.execute(sa.delete(Repository).where(
        Repository.id == repo_id, Repository.user_id == auth[0].user_id))
    if not result.rowcount:
        raise HTTPException(404, "Selection unavailable")
    db.commit()
    return Response(status_code=204)
