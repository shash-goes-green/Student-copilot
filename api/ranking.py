"""Compute private fit scores on demand. Never save a student's results on a shared job."""
from collections import defaultdict
from math import floor
import re
from typing import Literal

import sqlalchemy as sa

from database import Job, JobRequirement, Skill
from job_signals import GRADUATION
from matching import compare, job_skills, passport_ratings
from ratings import SKILLS

Eligibility = Literal["pass", "unknown", "fail"]
Order = Literal["match", "newest"]
WEIGHTS = {"required": 60, "preferred": 25, "semantic": 15}
# A bare year mention or a preference is not a hard restriction.
HARD_YEAR = re.compile(
    r"(?:only (?:the )?(?:class|batch) of 20\d\d|(?:class|batch) of 20\d\d only|"
    r"(?:required graduation year|graduation year required)\s*:\s*20\d\d|"
    r"graduation year\s*:\s*20\d\d (?:only|required)|20\d\d (?:graduates|batch) only)", re.I)


def restriction(job, description):
    structured = (job.eligibility or {}).get("graduation_year", "")
    if re.fullmatch(r"20\d\d", structured):
        return int(structured)
    years = (job.signals or {}).get("years", [])
    if len(years) != 1:
        return None
    for line in (job.title, *description.splitlines()):
        text = " ".join(line.strip(" \t•*-.").split())
        if HARD_YEAR.fullmatch(text) and GRADUATION.search(text) and str(years[0]) in text:
            return years[0]
    return None


def weighted_score(breakdown):
    available = {key: weight for key, weight in WEIGHTS.items() if breakdown.get(key) is not None}
    if not available:
        return None
    points = sum(breakdown[key] * weight for key, weight in available.items())
    return floor(100 * points / sum(available.values()) + .5)


def explain(match, required_year, year, warnings):
    status = "unknown" if not required_year or not year else "pass" if year == required_year else "fail"
    parts = {key: group["coverage"] for key, group in match.items()}
    parts["semantic"] = None
    items = [item for group in match.values() for item in group["items"]]
    reason = None
    if status == "fail":
        reason = "graduation_year"
    elif warnings:
        reason = "warning"
    elif not items:
        reason = "no_requirements"
    elif all(item["state"] == "unassessed" for item in items):
        reason = "outside_passport"
    return dict(eligibility=status, required_year=required_year, unranked_reason=reason,
                score=None if reason else weighted_score(parts), breakdown=parts,
                gaps=[item["slug"] for item in items if item["state"] in ("partial", "missing_evidence")],
                unassessed=[item["slug"] for item in items if item["state"] == "unassessed"])


def detail_match(db, job, user):
    data = job_skills(db, job.id, user.id)
    result = explain(data["skill_match"], restriction(job, job.description), user.grad_year,
                     (job.signals or {}).get("warnings"))
    return {**data, **result}


def ranked(db, pairs, user, order, eligibility, ranked_only):
    """Input is already authorized, filtered, deduplicated and newest first."""
    if not pairs:
        return []
    ids = [job.id for job, _ in pairs]
    requirements = defaultdict(list)
    query = (sa.select(JobRequirement.job_id, Skill.slug, JobRequirement.priority)
             .join_from(JobRequirement, Skill)
             .where(JobRequirement.job_id.in_(ids), JobRequirement.priority != "mentioned")
             .order_by(Skill.name))
    for job_id, slug, priority in db.execute(query):
        requirements[job_id].append(dict(slug=slug, priority=priority))

    # Fetch descriptions only for possible single-year restrictions, in one query.
    candidates = [job.id for job, _ in pairs if len((job.signals or {}).get("years", [])) == 1]
    texts = dict(db.execute(sa.select(Job.id, Job.description).where(Job.id.in_(candidates))).all()) if candidates else {}
    ratings = None
    results = []
    for job, card in pairs:
        rows = requirements[job.id]
        if ratings is None and any(row["slug"] in SKILLS for row in rows):
            ratings = passport_ratings(db, user.id)
        match = compare(rows, ratings or [])
        result = explain(match, restriction(job, texts.get(job.id, "")), user.grad_year,
                         (job.signals or {}).get("warnings"))
        if not eligibility and order == "match" and result["eligibility"] == "fail":
            continue
        if eligibility and result["eligibility"] != eligibility:
            continue
        if ranked_only and result["score"] is None:
            continue
        results.append({**card, **result})
    if order == "match":
        # Stable ties retain the catalog's timestamp and UUID ordering.
        results.sort(key=lambda row: (row["score"] is None, row["eligibility"] == "fail", -(row["score"] or 0)))
    return results
