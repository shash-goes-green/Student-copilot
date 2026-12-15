"""Derive the signed-in student's current ratings from active route citations."""
from collections import defaultdict
from urllib.parse import quote

import sqlalchemy as sa
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from database import Repository, get_session
from evidence import saved_routes
from identity import authenticated

router = APIRouter(prefix="/api/v1/skills")
SKILLS = {"fastapi": "FastAPI", "flask": "Flask"}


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
        fingerprints = {row.id: row.fingerprint for row in repo.evidence}
        links = repo.analysis.get("_test_links", {})
        for item in saved_routes(repo):
            if item["skill"] not in SKILLS:
                continue
            path = quote(item["path"], safe="/")
            url = f"https://github.com/{repo.full_name}/blob/{item['sha']}/{path}#L{item['line']}"
            test = None
            link = links.get(fingerprints[item["id"]])
            if (link and link["app"] == item["path"] and repo.file_index.get(link["app"]) == link["app_blob"]
                    and repo.file_index.get(link["path"]) == link["blob"]):
                test_path = quote(link["path"], safe="/")
                test = dict(path=link["path"], sha=link["sha"], line=link["line"],
                            url=f"https://github.com/{repo.full_name}/blob/{link['sha']}/{test_path}#L{link['line']}")
            grouped[item["skill"]].append(dict(
                **item, repo_id=repo.id, project=repo.full_name, lines=[item["line"]],
                url=url, excluded=False, test=test))
    return grouped


@router.get("")
def skills(auth=Depends(authenticated), db: Session = Depends(get_session)):
    ratings = []
    for slug, items in sorted(support(db, auth[0].user_id).items()):
        projects = {item["repo_id"] for item in items}
        tested = {item["repo_id"] for item in items if item["test"]}
        level, confidence = rate(projects, tested=tested)
        routes = "route" if len(items) == 1 else "routes"
        repos = "project" if len(projects) == 1 else "projects"
        tests = (f"Matching test code is linked to you in {len(tested)} "
                 f"{'project' if len(tested) == 1 else 'projects'}. Test results are unverified."
                 if tested else "No matching test has been linked to you.")
        rationale = (f"GitHub links you to {len(items)} {SKILLS[slug]} {routes} "
                     f"across {len(projects)} {repos}. {tests} Independent review is pending.")
        ratings.append(dict(slug=slug, name=SKILLS[slug], level=level, confidence=confidence,
                            rationale=rationale, related=[], rule_version=2, evidence=items))
    return ratings


@router.get("/{slug}/evidence")
def citations(slug: str, auth=Depends(authenticated), db: Session = Depends(get_session)):
    return support(db, auth[0].user_id).get(slug, [])
