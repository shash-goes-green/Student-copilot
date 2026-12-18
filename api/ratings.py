"""Derive the signed-in student's current ratings from active code citations."""
from collections import defaultdict
from urllib.parse import quote
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy.orm import Session, joinedload

from database import Evidence, Repository, User, get_session
from evidence import saved_implementations
from identity import authenticated

router = APIRouter(prefix="/api/v1")
SKILLS = {"fastapi": "FastAPI", "flask": "Flask", "python": "Python", "sql": "SQL", "postgresql": "PostgreSQL"}


def rate(implemented, *, tested=frozenset(), reviewed=frozenset()):
    """Inputs are distinct project IDs with verified support for one skill."""
    if not implemented:
        return None
    tested_count = len(implemented & tested)
    level = 1 + min(2, tested_count)
    confidence = "high" if implemented & reviewed else "medium"
    return level, confidence


def support(db, owner):
    # Load the report and its citations in one query so concurrent syncs cannot
    # mix revisions. The last verified blob determines which citations count.
    query = (sa.select(Repository)
             .where(Repository.user_id == owner, Repository.evidence.any())
             .options(joinedload(Repository.evidence))
             .order_by(Repository.full_name, Repository.id))
    grouped = defaultdict(list)
    for repo in db.scalars(query).unique():
        if (repo.analysis or {}).get("fork") is not False:
            continue
        rows = {row.id: row for row in repo.evidence}
        links = repo.analysis.get("_test_links", {})
        for item in saved_implementations(repo, include_excluded=True):
            if item["skill"] not in SKILLS:
                continue
            path = quote(item["path"], safe="/")
            url = f"https://github.com/{repo.full_name}/blob/{item['sha']}/{path}#L{item['line']}"
            test = None
            row = rows[item["id"]]
            link = links.get(row.fingerprint)
            if (link and link["app"] == item["path"] and repo.file_index.get(link["app"]) == link["app_blob"]
                    and repo.file_index.get(link["path"]) == link["blob"]):
                test_path = quote(link["path"], safe="/")
                test = dict(path=link["path"], sha=link["sha"], line=link["line"],
                            url=f"https://github.com/{repo.full_name}/blob/{link['sha']}/{test_path}#L{link['line']}")
            grouped[item["skill"]].append(dict(
                **item, repo_id=repo.id, project=repo.full_name, lines=[item["line"]],
                url=url, excluded=row.excluded, test=test))
    return grouped


def summarize(grouped):
    ratings = []
    excluded = []
    projects_by_skill = {}
    for slug, citations in sorted(grouped.items()):
        excluded.extend(item for item in citations if item["excluded"])
        items = [item for item in citations if not item["excluded"]]
        if not items:
            continue
        projects = {item["repo_id"] for item in items}
        projects_by_skill[slug] = projects
        tested = {item["repo_id"] for item in items if item["test"]}
        level, confidence = rate(projects, tested=tested)
        noun = items[0]["kind"]
        implementations = noun if len(items) == 1 else "queries" if noun == "query" else noun + "s"
        repos = "project" if len(projects) == 1 else "projects"
        tests = (f"Matching test code is linked to you in {len(tested)} "
                 f"{'project' if len(tested) == 1 else 'projects'}. Test results are unverified."
                 if tested else "No matching test has been linked to you.")
        if noun == "query":
            tests = "Query test linking is unavailable. SQL evidence is limited to level 1."
            if slug == "postgresql":
                tests += " PostgreSQL syntax is a clue. The database engine is unverified."
        rationale = (f"GitHub links you to {len(items)} {SKILLS[slug]} {implementations} "
                     f"across {len(projects)} {repos}. {tests} Independent review is pending.")
        ratings.append(dict(slug=slug, name=SKILLS[slug], level=level, confidence=confidence,
                            rationale=rationale, related=[], rule_version=2, evidence=items))
    # A connection describes shared work only. It never changes a level.
    for rating in ratings:
        slug = rating["slug"]
        rating["related"] = sorted(other for other, projects in projects_by_skill.items()
                                   if other != slug and projects_by_skill[slug] & projects)
    return dict(ratings=ratings, excluded=excluded)


@router.get("/skills")
def skills(auth=Depends(authenticated), db: Session = Depends(get_session)):
    return summarize(support(db, auth[0].user_id))["ratings"]


@router.get("/skills/review")
def review(auth=Depends(authenticated), db: Session = Depends(get_session)):
    return summarize(support(db, auth[0].user_id))


@router.get("/skills/{slug}/evidence")
def citations(slug: str, auth=Depends(authenticated), db: Session = Depends(get_session)):
    return support(db, auth[0].user_id).get(slug, [])


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    excluded: StrictBool


@router.patch("/evidence/{evidence_id}")
def decide(evidence_id: UUID, decision: Decision, auth=Depends(authenticated), db: Session = Depends(get_session)):
    owner = auth[0].user_id
    row = db.scalar(sa.select(Evidence).join(Repository).where(
        Evidence.id == evidence_id, Repository.user_id == owner
    ).with_for_update(of=Evidence))
    if row is None:
        raise HTTPException(404, "Evidence unavailable")
    if row.excluded != decision.excluded:
        row.excluded = decision.excluded
        db.execute(sa.update(User).where(User.id == owner).values(evidence_version=User.evidence_version + 1))
        db.commit()
    return dict(id=evidence_id, excluded=decision.excluded)
