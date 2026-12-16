"""Common job records for trusted feed adapters and private imports."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, field_validator
from sqlalchemy.orm import Session

from database import Job, JobSource, get_session
from identity import authenticated

router = APIRouter(prefix="/api/v1/jobs")


class Posting(BaseModel):
    """Validated complete snapshot. Never fetch the supplied URL."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    provider: Literal["greenhouse", "lever", "manual"]
    external_id: str = Field(min_length=1, max_length=200)
    board: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.-]{1,100}$")
    source_url: HttpUrl | None = None
    employer: str = Field(min_length=1, max_length=240)
    title: str = Field(min_length=1, max_length=240)
    location: str | None = Field(default=None, max_length=500)
    employment_type: str | None = Field(default=None, max_length=100)
    experience: str | None = Field(default=None, max_length=300)
    description: str = Field(min_length=1, max_length=100_000)
    eligibility: dict[str, str] = Field(default_factory=dict, max_length=30)
    deadline: AwareDatetime | None = None
    status: Literal["open", "closed"] = "open"

    @field_validator("title", "employer", "location", "experience", "employment_type", mode="before")
    @classmethod
    def clean_label(cls, value):
        return (" ".join(value.split()) or None) if isinstance(value, str) else value

    @field_validator("source_url")
    @classmethod
    def link_only(cls, value):
        if value and (value.username or value.password):
            raise ValueError("Links must not contain credentials")
        return value


def utc(value):
    # SQLite returns the UTC timestamp without its timezone on reload.
    if value is None:
        return None
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


def store_posting(db: Session, posting: Posting, *, owner: UUID | None = None):
    """Caller supplies the authenticated owner for manual imports and commits the batch."""
    if posting.provider == "manual":
        if not isinstance(owner, UUID) or posting.board:
            raise ValueError("Manual imports require an owner and no board")
        scope = str(owner)
    else:
        if owner is not None or not posting.board or not posting.source_url:
            raise ValueError("Shared jobs require a board and a source URL")
        scope = posting.board.lower()
    key = scope + ":" + posting.external_id
    url = str(posting.source_url) if posting.source_url else None
    fields = posting.model_dump(exclude={"provider", "external_id", "board", "source_url"})
    fields.update(deadline=utc(posting.deadline), apply_type="external" if url else "unknown")
    now = datetime.now(timezone.utc)
    source = db.scalar(sa.select(JobSource).where(
        JobSource.provider == posting.provider, JobSource.external_key == key).with_for_update())
    if source is None:
        job = Job(id=uuid4(), user_id=owner, **fields)
        job.sources.append(JobSource(id=uuid4(), provider=posting.provider, external_key=key,
                                     url=url, last_seen=now))
        db.add(job)
    else:
        job = db.scalar(sa.select(Job).where(Job.id == source.job_id, Job.user_id == owner).with_for_update())
        if job is None:
            raise ValueError("Source ownership mismatch")
        changed = source.url != url
        for name, value in fields.items():
            old = getattr(job, name)
            if (utc(old) if name == "deadline" else old) != value:
                setattr(job, name, value)
                changed = True
        if changed:
            job.revision += 1
        source.url, source.last_seen = url, now
    db.flush()
    return job


def active(owner):
    return sa.select(Job).where(
        sa.or_(Job.user_id.is_(None), Job.user_id == owner),
        Job.status == "open",
        sa.or_(Job.deadline.is_(None), Job.deadline > datetime.now(timezone.utc)))


def summary(job):
    return dict(id=job.id, employer=job.employer, title=job.title, location=job.location,
                employment_type=job.employment_type, deadline=utc(job.deadline),
                eligibility="unknown", score=None, revision=job.revision,
                sources=[dict(provider=s.provider, url=s.url) for s in job.sources])


@router.get("")
def browse(cursor: int = Query(1, ge=1, le=1000000), limit: int = Query(20, ge=1, le=100),
           role: str | None = Query(None, max_length=240), location: str | None = Query(None, max_length=500),
           auth=Depends(authenticated), db: Session = Depends(get_session)):
    query = active(auth[0].user_id)
    for column, term in ((Job.title, role), (Job.location, location)):
        if term and term.strip():
            query = query.where(column.icontains(" ".join(term.split()), autoescape=True))
    query = query.order_by(Job.created_at.desc(), Job.id).offset((cursor - 1) * limit).limit(limit + 1)
    rows = db.scalars(query).all()
    return dict(items=[summary(row) for row in rows[:limit]], next_cursor=cursor+1 if len(rows) > limit else None)


@router.get("/{job_id}")
def detail(job_id: UUID, auth=Depends(authenticated), db: Session = Depends(get_session)):
    job = db.scalar(active(auth[0].user_id).where(Job.id == job_id))
    if job is None:
        raise HTTPException(404, "Job unavailable")
    return dict(**summary(job), description=job.description, experience=job.experience,
                eligibility_criteria=job.eligibility, apply_type=job.apply_type,
                source_url=job.sources[0].url if job.sources else None)
