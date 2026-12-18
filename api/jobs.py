"""Common job records for trusted feed adapters and private imports."""
from collections import defaultdict
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, field_validator
from sqlalchemy.orm import Session, defer

from database import Job, JobSource, JobRequirement, User, get_session
from ranking import Eligibility, Order, detail_match, ranked
from skill_rules_v1 import CATALOG, extract as extract_skills
from identity import authenticated
from job_signals import extract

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
    workplace_type: str | None = Field(default=None, max_length=100)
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
    fields = posting.model_dump(exclude={"provider", "external_id", "board", "source_url", "workplace_type"})
    fields["signals"] = extract(posting)
    fields.update(deadline=utc(posting.deadline), apply_type="external" if url else "unknown")
    now = datetime.now(timezone.utc)
    source = db.scalar(sa.select(JobSource).where(
        JobSource.provider == posting.provider, JobSource.external_key == key).with_for_update())
    refresh_skills = source is None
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
        refresh_skills = (job.title, job.description) != (posting.title, posting.description)
        for name, value in fields.items():
            old = getattr(job, name)
            if (utc(old) if name == "deadline" else old) != value:
                setattr(job, name, value)
                changed = True
        if changed:
            job.revision += 1
        source.url, source.last_seen = url, now
    db.flush()
    if refresh_skills:
        if source is not None:
            db.execute(sa.delete(JobRequirement).where(JobRequirement.job_id == job.id))
        for slug, values in extract_skills(job.title, job.description).items():
            db.add(JobRequirement(job_id=job.id, skill_id=CATALOG[slug]["id"], **values))
        db.flush()
    return job


def active(owner, now=None):
    return sa.select(Job).where(
        sa.or_(Job.user_id.is_(None), Job.user_id == owner),
        Job.status == "open",
        sa.or_(Job.deadline.is_(None), Job.deadline > (now or datetime.now(timezone.utc))))


def duplicates(now):
    """Only load descriptions for public candidates spanning both providers."""
    labels = (sa.func.lower(Job.employer), sa.func.lower(Job.title), sa.func.lower(Job.location))
    candidates = (active(None, now).with_only_columns(*labels).select_from(Job).join(JobSource)
                  .where(JobSource.provider.in_(("greenhouse", "lever")), Job.location.is_not(None))
                  .group_by(*labels).having(sa.func.count(sa.distinct(JobSource.provider)) > 1))
    return (active(None, now).where(sa.tuple_(*labels).in_(candidates))
            .order_by(Job.created_at, Job.id))


def group_duplicates(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[(row.employer.lower(), row.title.lower(), row.location.lower())].append(row)
    aliases, uncertain, hidden = {}, set(), set()
    for group in groups.values():
        providers = [s.provider for job in group for s in job.sources]
        if len(set(providers)) < 2:
            continue
        if len(group) == 2 and sorted(providers) == ["greenhouse", "lever"]:
            first, second = group
            # Keep disagreements separate, but ignore casing in quoted evidence.
            compatible = all((first.signals or {}).get(k) == (second.signals or {}).get(k)
                             for k in ("stage", "workplace", "years", "warnings"))
            compatible &= all(not a or not b or a == b for a, b in (
                (first.employment_type, second.employment_type), (first.experience, second.experience)))
            if (compatible and first.deadline == second.deadline and first.eligibility == second.eligibility
                    and first.description.split() == second.description.split()):
                hidden.add(second.id)
                aliases[first.id] = second
                aliases[second.id] = first
                continue
        uncertain.update(job.id for job in group)
    return aliases, uncertain, hidden


def summary(job, aliases, uncertain):
    partner = aliases.get(job.id)
    sources = job.sources + partner.sources if partner else job.sources
    return dict(id=job.id, employer=job.employer, title=job.title, location=job.location,
                employment_type=job.employment_type or (partner.employment_type if partner else None),
                deadline=utc(job.deadline), possible_duplicate=job.id in uncertain,
                revision=job.revision,
                sources=[dict(provider=s.provider, url=s.url) for s in sources])


@router.get("")
def browse(cursor: int = Query(1, ge=1, le=1000000), limit: int = Query(20, ge=1, le=100),
           sort: Order = "newest", eligibility: Eligibility | None = None, ranked_only: bool = False,
           role: str | None = Query(None, max_length=240), location: str | None = Query(None, max_length=500),
           auth=Depends(authenticated), db: Session = Depends(get_session)):
    now = datetime.now(timezone.utc)
    aliases, uncertain, hidden = group_duplicates(db.scalars(duplicates(now)))
    query = active(auth[0].user_id, now)
    if aliases:
        # Keep the oldest job ID visible and collapse before counting pages.
        query = query.where(Job.id.not_in(hidden))
    for column, term in ((Job.title, role), (Job.location, location)):
        if term and term.strip():
            query = query.where(column.icontains(" ".join(term.split()), autoescape=True))
    query = query.options(defer(Job.description)).order_by(Job.created_at.desc(), Job.id)
    start = (cursor - 1) * limit
    if sort == "newest" and not eligibility and not ranked_only:
        query = query.offset(start).limit(limit + 1)
        start = 0
    pairs = [(row, summary(row, aliases, uncertain)) for row in db.scalars(query)]
    rows = ranked(db, pairs, db.get(User, auth[0].user_id), sort, eligibility, ranked_only)
    return dict(items=rows[start:start+limit],
                next_cursor=cursor+1 if len(rows) > start+limit else None)


@router.get("/{job_id}")
def detail(job_id: UUID, auth=Depends(authenticated), db: Session = Depends(get_session)):
    now = datetime.now(timezone.utc)
    job = db.scalar(active(auth[0].user_id, now).where(Job.id == job_id))
    if job is None:
        raise HTTPException(404, "Job unavailable")
    aliases, uncertain, _ = group_duplicates(db.scalars(duplicates(now))) if job.user_id is None else ({}, set(), set())
    return dict(**summary(job, aliases, uncertain), description=job.description, experience=job.experience,
                eligibility_criteria=job.eligibility, apply_type=job.apply_type,
                **detail_match(db, job, db.get(User, auth[0].user_id)),
                source_url=job.sources[0].url if job.sources else None)
