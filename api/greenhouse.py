"""Read configured public Greenhouse boards. No application submissions."""
import json
import logging
import os
import re
from html import unescape
from html.parser import HTMLParser

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import engine
from jobs import Posting, store_posting

MAX_BYTES = 12 * 1024 * 1024
TOKEN = re.compile(r"[a-z0-9][a-z0-9_-]{0,99}")
log = logging.getLogger(__name__)


def boards():
    configured = {}
    for entry in os.getenv("GREENHOUSE_BOARDS", "").split(";"):
        if not entry.strip():
            continue
        token, _, employer = entry.partition("=")
        token, employer = token.strip().lower(), employer.strip()
        if not TOKEN.fullmatch(token) or not 1 <= len(employer) <= 240 or token in configured:
            raise ValueError("Invalid Greenhouse configuration")
        configured[token] = employer
    return configured


class Description(HTMLParser):
    """Collect visible text only. Consumers must still render it as plain text."""
    def __init__(self):
        super().__init__()
        self.hidden = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden = True
        elif tag in ("br", "p", "li", "div", "h1", "h2", "h3", "h4", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = False
        elif tag in ("p", "li", "div", "h1", "h2", "h3", "h4", "tr"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain_text(content):
    if not isinstance(content, str):
        raise ValueError("Missing content")
    parser = Description()
    parser.feed(unescape(content))
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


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
                       description=plain_text(row.get("content")))
        if not item.source_url or item.source_url.scheme != "https":
            raise ValueError("Missing secure posting link")
        yield item


def download(token):
    if not TOKEN.fullmatch(token):
        raise ValueError("Invalid board token")
    url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
    with httpx.stream("GET", url, params={"content": "true"}, follow_redirects=False,
                      headers={"Accept": "application/json", "Accept-Encoding": "identity"},
                      timeout=15) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_bytes(chunk_size=65536):
            if len(body) + len(chunk) > MAX_BYTES:
                raise ValueError("Board exceeds size limit")
            body.extend(chunk)
    return json.loads(body)


def refresh(db, configured):
    """Own one transaction per board. Absence is never proof of closure."""
    results = {}
    for token, employer in configured.items():
        try:
            items = list(postings(token, employer, download(token)))
            for item in items:
                store_posting(db, item)
            db.commit()
            results[token] = len(items)
        except (httpx.HTTPError, ValueError, SQLAlchemyError, RecursionError) as error:
            db.rollback()
            # Validation and database messages can contain whole job descriptions.
            log.warning("Greenhouse refresh failed (%s)", type(error).__name__)
            results[token] = None
    return results


def run():
    with Session(engine()) as db:
        return refresh(db, boards())


if __name__ == "__main__":
    counts = run()
    print(json.dumps(counts))
    raise SystemExit(1 if None in counts.values() else 0)
