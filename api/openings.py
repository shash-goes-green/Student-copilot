"""Dashboard listings require a recent public board observation and a matching link."""
from datetime import datetime, timedelta, timezone
import re
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, defer, joinedload

from database import Job, User, get_session
from job_signals import for_student
from feeds import boards
from identity import authenticated
from jobs import active, group_duplicates, summary, utc
from ranking import Eligibility, Order, detail_match, ranked

router = APIRouter(prefix="/api/v1/openings", dependencies=[Depends(authenticated)])


def board_link(job, allowed, now):
    # Each feed has its own job row. Cross-provider aliases are computed later.
    if job.user_id is not None or len(job.sources) != 1:
        return False
    source, = job.sources
    board, _, key = source.external_key.partition(":")
    if (not source.listed or not now - timedelta(hours=24) <= utc(source.last_seen) <= now
            or allowed.get(source.provider, {}).get(board) != job.employer):
        return False
    # Exact HTTPS URLs exclude credentials, other boards, redirects and query parameters.
    if source.provider == "greenhouse" and re.fullmatch(r"[1-9][0-9]*", key):
        return source.url in (f"https://{host}.greenhouse.io/{board}/jobs/{key}"
                              for host in ("job-boards", "boards"))
    if source.provider == "lever" and re.fullmatch(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", key):
        return source.url == f"https://jobs.lever.co/{board}/{key}"
    return False


def catalog(db):
    now = datetime.now(timezone.utc)
    allowed = {name: boards(name.upper() + "_BOARDS") for name in ("lever", "greenhouse")}
    query = (active(None, now).options(joinedload(Job.sources), defer(Job.description))
             .order_by(Job.created_at, Job.id))
    jobs = [job for job in db.scalars(query).unique() if board_link(job, allowed, now)]
    groups = group_duplicates(job for job in jobs if job.location)
    return jobs, groups


def card(job, aliases, uncertain, year):
    data = summary(job, aliases, uncertain)
    data["signals"] = for_student(job.signals, year)
    sources = [job.sources[0]]
    if job.id in aliases:
        sources.append(aliases[job.id].sources[0])
    for link, source in zip(data["sources"], sources):
        link["last_seen"] = utc(source.last_seen)
    return data


@router.get("")
def openings(role: str = Query("", max_length=240), location: str = Query("", max_length=500),
             employer: str = Query("", max_length=240), provider: Literal["greenhouse", "lever"] | None = None,
             cursor: int = Query(1, ge=1, le=1000000), limit: int = Query(8, ge=1, le=50),
             db: Session = Depends(get_session),
             stage: Literal["internship", "entry"] | None = None,
             workplace: Literal["remote", "hybrid", "onsite"] | None = None,
             sort: Order = "match", eligibility: Eligibility | None = None, ranked_only: bool = False,
             show_all: bool = False,
             auth=Depends(authenticated)):
    user = db.get(User, auth[0].user_id)
    jobs, (aliases, uncertain, hidden) = catalog(db)
    role = " ".join(role.casefold().split())
    location = " ".join(location.casefold().split())
    results = []
    for job in reversed(jobs):
        if job.id in hidden or (employer and job.employer != employer):
            continue
        if role not in job.title.casefold() or location not in (job.location or "").casefold():
            continue
        signals = job.signals or {}
        if (stage and signals.get("stage") != stage) or (workplace and signals.get("workplace") != workplace):
            continue
        item = card(job, aliases, uncertain, user.grad_year)
        if not provider or any(link["provider"] == provider for link in item["sources"]):
            results.append((job, item))
    results = ranked(db, results, user, sort, eligibility, ranked_only)
    start = (cursor - 1) * limit
    return dict(items=results if show_all else results[start:start+limit], total=len(results),
                ranked_count=sum(item["score"] is not None for item in results),
                employers=sorted({job.employer for job in jobs}, key=str.casefold),
                next_cursor=cursor+1 if not show_all and start+limit < len(results) else None)


@router.get("/{job_id}")
def opening(job_id: UUID, db: Session = Depends(get_session), auth=Depends(authenticated)):
    user = db.get(User, auth[0].user_id)
    jobs, (aliases, uncertain, _) = catalog(db)
    for job in jobs:
        if job.id == job_id:
            return dict(**card(job, aliases, uncertain, user.grad_year), description=job.description,
                        **detail_match(db, job, user),
                        experience=job.experience, eligibility_criteria=job.eligibility)
    raise HTTPException(404, "Opening no longer available")
