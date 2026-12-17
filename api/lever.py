"""Import public job postings from configured global Lever sites."""
import json
import logging
from uuid import UUID

from sqlalchemy.orm import Session

import feeds
from database import engine
from jobs import Posting

PAGE = 50
MAX_PAGES = 20


def description(row):
    sections = [row.get("descriptionPlain") or ""]
    lists = row.get("lists", [])
    if not isinstance(lists, list):
        raise ValueError("Invalid lists")
    for section in lists:
        if not isinstance(section, dict):
            raise ValueError("Invalid section")
        sections.extend([section.get("text") or "", feeds.plain_text(section.get("content"))])
    sections.append(row.get("additionalPlain") or "")
    if not all(isinstance(value, str) for value in sections):
        raise ValueError("Invalid description")
    return "\n\n".join(value.strip() for value in sections if value.strip())


def load(token, employer):
    if not feeds.TOKEN.fullmatch(token):
        raise ValueError("Invalid site")
    seen = set()
    for page in range(MAX_PAGES):
        rows = feeds.read_json(f"https://api.lever.co/v0/postings/{token}",
                               {"mode": "json", "skip": page * PAGE, "limit": PAGE})
        if not isinstance(rows, list) or len(rows) > PAGE:
            raise ValueError("Invalid page")
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                raise ValueError("Invalid posting")
            key = str(UUID(row["id"]))
            if key in seen:
                raise ValueError("Repeated posting during pagination")
            seen.add(key)
            categories = row.get("categories", {})
            if not isinstance(categories, dict):
                raise ValueError("Invalid categories")
            item = Posting(provider="lever", board=token, external_id=key, employer=employer,
                           title=row.get("text"), location=categories.get("location"),
                           employment_type=categories.get("commitment"), description=description(row),
                           workplace_type=row.get("workplaceType"), source_url=row.get("hostedUrl"))
            link = item.source_url
            if (not link or link.scheme != "https" or link.host != "jobs.lever.co" or link.port != 443
                    or link.path.lower().rstrip("/") != f"/{token}/{key}"):
                raise ValueError("Unexpected listing link")
            yield item
        if len(rows) < PAGE:
            return
    raise ValueError("Board exceeds page limit")


def refresh(db):
    return feeds.refresh(db, feeds.boards("LEVER_BOARDS"), load, logging.getLogger(__name__), "lever")


def run():
    with Session(engine()) as db:
        return refresh(db)


if __name__ == "__main__":
    counts = run()
    print(json.dumps(counts))
    raise SystemExit(1 if None in counts.values() else 0)
