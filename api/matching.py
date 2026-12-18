"""Compare a single authorized job with the current student's passport."""
import sqlalchemy as sa

from database import JobRequirement, Skill
from ratings import SKILLS, summarize, support


def compare(requirements, ratings):
    by_slug = {rating["slug"]: rating for rating in ratings}
    result = {}
    for priority in ("required", "preferred"):
        items = []
        points = 0
        for skill in requirements:
            if skill["priority"] != priority:
                continue
            slug = skill["slug"]
            rating = by_slug.get(slug)
            if rating is None:
                state = "missing_evidence" if slug in SKILLS else "unassessed"
                items.append(dict(slug=slug, state=state, level=None, citation=None))
                continue
            level = rating["level"]
            points += min(level, 2)
            # Prefer a route with linked test code when explaining higher levels.
            evidence = rating["evidence"]
            route = next((row for row in evidence if row["test"]), evidence[0])
            citation = dict(project=route["project"], url=route["url"],
                            test_url=route["test"]["url"] if route["test"] else None)
            items.append(dict(slug=slug, state="partial" if level == 1 else "covered",
                              level=level, citation=citation))
        result[priority] = dict(items=items, coverage=points / (2 * len(items)) if items else None)
    return result


def passport_ratings(db, owner):
    return summarize(support(db, owner))["ratings"]


def job_skills(db, job_id, owner):
    R = JobRequirement
    query = (sa.select(Skill.slug, Skill.name, Skill.category, R.priority, R.original_text, R.source, R.line)
             .join_from(R, Skill).where(R.job_id == job_id).order_by(Skill.name))
    rows = [dict(row) for row in db.execute(query).mappings()]
    needs_passport = any(row["priority"] != "mentioned" and row["slug"] in SKILLS for row in rows)
    ratings = passport_ratings(db, owner) if needs_passport else []
    return dict(skill_requirements=rows, skill_match=compare(rows, ratings))
