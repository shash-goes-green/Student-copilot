"""Student-owned pasted jobs. Source links are untrusted and never fetched."""
import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, field_validator
from sqlalchemy.orm import Session, defer

from database import Job, JobSource, Task, User, get_session
from identity import authenticated, limit
from job_signals import for_student
from jobs import Posting, store_posting, utc
from ranking import detail_match

router = APIRouter(prefix="/api/v1")


class Paste(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    description: str = Field(min_length=1, max_length=30000)
    source_url: HttpUrl | None = None
    title: str | None = Field(None, max_length=240)
    employer: str | None = Field(None, max_length=240)
    location: str | None = Field(None, max_length=500)
    deadline: AwareDatetime | None = None

    @field_validator("title", "employer", "location", "description")
    @classmethod
    def plain(cls, value):
        if value and "\0" in value:
            raise ValueError("Invalid text")
        return value

    @field_validator("source_url")
    @classmethod
    def external(cls, value):
        if value is not None and (value.scheme != "https" or value.username or value.password or
                                  value.port != 443 or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}", value.host or "")
                                  or value.host.endswith((".local", ".localhost", ".internal"))):
            raise ValueError("Use a public HTTPS link")
        return value


def digest(parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def posting(body):
    lines = body.description.splitlines()

    def field(labels):
        for line in lines:
            match = re.fullmatch(rf"(?:{labels})\s*:\s*(.+)", line.strip(), re.I)
            if match:
                return match[1].strip()

    title = body.title or field("job title|title|role") or lines[0].strip()
    employer = body.employer or field("company|employer") or "Employer unspecified"
    location = body.location or field("location")
    if body.source_url:
        link = urlsplit(str(body.source_url))
        params = [(k, v) for k, v in parse_qsl(link.query, keep_blank_values=True)
                  if not k.lower().startswith("utm_") and k.lower() not in ("trk", "gh_src", "refid", "trackingid")]
        identity = ["url", urlunsplit(link._replace(query=urlencode(sorted(params)), fragment=""))]
    else:
        identity = ["text", *(" ".join(value.casefold().split()) for value in
                              (title, employer, location or "", body.description))]
    return Posting(provider="manual", external_id=digest(identity), title=title[:240], employer=employer[:240],
                   location=location[:500] if location else None, source_url=body.source_url,
                   description=body.description, deadline=body.deadline)


def private(owner):
    return sa.select(Job).where(Job.user_id == owner, Job.sources.any(JobSource.provider == "manual"))


@router.post("/jobs", status_code=202)
def import_job(body: Paste, key: str = Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_.:-]{1,128}$"),
               auth=Depends(authenticated), db: Session = Depends(get_session)):
    owner = auth[0].user_id
    # Serialize saves for this account so simultaneous retries share one record.
    db.scalar(sa.select(User.id).where(User.id == owner).with_for_update())
    fingerprint = digest(body.model_dump(mode="json"))
    task = db.scalar(sa.select(Task).where(Task.user_id == owner, Task.kind == "import", Task.key == key))
    if task:
        if task.selections["digest"] != fingerprint:
            raise HTTPException(409, "Request key already used")
        return dict(task_id=task.id, **task.result)
    limit(("import", owner), 20)
    item = posting(body)
    found = db.scalar(private(owner).join(JobSource).where(
        JobSource.provider == "manual", JobSource.external_key == f"{owner}:{item.external_id}"))
    job = found or store_posting(db, item, owner=owner)
    result = dict(job_id=str(job.id), duplicate=found is not None)
    task_id = uuid4()
    db.add(Task(id=task_id, user_id=owner, kind="import", key=key, state="succeeded",
                attempts=1, selections={"digest": fingerprint}, result=result))
    db.commit()
    return dict(task_id=task_id, **result)


def describe(job, year):
    return dict(id=job.id, title=job.title, employer=job.employer, location=job.location,
                source_url=job.sources[0].url, deadline=utc(job.deadline), created_at=utc(job.created_at),
                eligibility="unknown", signals=for_student(job.signals, year))


@router.get("/imports")
def imports(cursor: int = Query(1, ge=1, le=1000000), limit: int = Query(10, ge=1, le=50),
            auth=Depends(authenticated), db: Session = Depends(get_session)):
    user = db.get(User, auth[0].user_id)
    query = private(user.id)
    total = db.scalar(sa.select(sa.func.count()).select_from(query.subquery()))
    rows = db.scalars(query.options(defer(Job.description)).order_by(Job.created_at.desc(), Job.id)
                      .offset((cursor-1)*limit).limit(limit))
    return dict(items=[describe(job, user.grad_year) for job in rows], total=total,
                next_cursor=cursor+1 if cursor*limit < total else None)


@router.get("/imports/{job_id}")
def detail(job_id: UUID, auth=Depends(authenticated), db: Session = Depends(get_session)):
    user = db.get(User, auth[0].user_id)
    job = db.scalar(private(user.id).where(Job.id == job_id))
    if job is None:
        raise HTTPException(404, "Import unavailable")
    match = detail_match(db, job, user)
    if job.deadline and utc(job.deadline) <= datetime.now(timezone.utc):
        match.update(score=None, unranked_reason="expired")
    return {**describe(job, user.grad_year), "description": job.description, **match}


@router.delete("/imports/{job_id}", status_code=204)
def remove(job_id: UUID, auth=Depends(authenticated), db: Session = Depends(get_session)):
    owner = auth[0].user_id
    db.scalar(sa.select(User.id).where(User.id == owner).with_for_update())
    removed = db.execute(sa.delete(Job).where(Job.id == job_id, Job.user_id == owner,
                         Job.sources.any(JobSource.provider == "manual")).execution_options(synchronize_session=False))
    if not removed.rowcount:
        raise HTTPException(404, "Import unavailable")
    db.execute(sa.delete(Task).where(Task.user_id == owner, Task.kind == "import",
               Task.result["job_id"].as_string() == str(job_id)).execution_options(synchronize_session=False))
    db.commit()
    return Response(status_code=204)
