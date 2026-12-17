"""Read configured public Greenhouse boards. No application submissions."""
import json
import logging

from sqlalchemy.orm import Session

import feeds
from database import engine
from jobs import Posting


def boards():
    return feeds.boards("GREENHOUSE_BOARDS")


def postings(token, employer, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("meta"), dict):
        raise ValueError("Missing board metadata")
    rows, total = payload.get("jobs"), payload["meta"].get("total")
    if not isinstance(rows, list) or type(total) is not int or total != len(rows):
        raise ValueError("Incomplete board")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or "internal_job_id" not in row:
            raise ValueError("Invalid post")
        if row["internal_job_id"] is None:  # Prospect pools are not open positions.
            continue
        post_id = row.get("id")
        if type(post_id) is not int or post_id <= 0 or post_id in seen:
            raise ValueError("Invalid or repeated post ID")
        seen.add(post_id)
        location = row.get("location")
        if location is not None and not isinstance(location, dict):
            raise ValueError("Invalid location")
        item = Posting(provider="greenhouse", board=token, employer=employer,
                       external_id=str(post_id), title=row.get("title"),
                       location=(location or {}).get("name"), source_url=row.get("absolute_url"),
                       description=feeds.plain_text(row.get("content")))
        if not item.source_url or item.source_url.scheme != "https":
            raise ValueError("Missing secure posting link")
        yield item


def download(token):
    if not feeds.TOKEN.fullmatch(token):
        raise ValueError("Invalid board token")
    url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
    return feeds.read_json(url, {"content": "true"})


def refresh(db, configured):
    def load(token, employer):
        return postings(token, employer, download(token))

    return feeds.refresh(db, configured, load, logging.getLogger(__name__), "greenhouse")


def run():
    with Session(engine()) as db:
        return refresh(db, boards())


if __name__ == "__main__":
    counts = run()
    print(json.dumps(counts))
    raise SystemExit(1 if None in counts.values() else 0)
