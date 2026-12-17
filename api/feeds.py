"""Shared safeguards for configured public job feeds."""
import json
import os
import re
from html import unescape
from html.parser import HTMLParser

import httpx
import sqlalchemy as sa
from sqlalchemy.exc import SQLAlchemyError

from database import JobSource
from jobs import store_posting

MAX_BYTES = 12 * 1024 * 1024
TOKEN = re.compile(r"[a-z0-9][a-z0-9_-]{0,99}")


def boards(variable):
    configured = {}
    for entry in os.getenv(variable, "").split(";"):
        if not entry.strip():
            continue
        token, _, employer = entry.partition("=")
        token, employer = token.strip().lower(), employer.strip()
        if not TOKEN.fullmatch(token) or not 1 <= len(employer) <= 240 or token in configured:
            raise ValueError("Invalid job board configuration")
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


def read_json(url, params):
    with httpx.stream("GET", url, params=params, follow_redirects=False,
                      headers={"Accept": "application/json", "Accept-Encoding": "identity"},
                      timeout=15) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_bytes(chunk_size=65536):
            if len(body) + len(chunk) > MAX_BYTES:
                raise ValueError("Board exceeds size limit")
            body.extend(chunk)
    return json.loads(body)


def refresh(db, configured, load, log, provider):
    """Update board presence atomically without deleting historical jobs."""
    results = {}
    for token, employer in configured.items():
        try:
            items = list(load(token, employer))
            for item in items:
                store_posting(db, item)
            keys = [token + ":" + item.external_id for item in items]
            db.execute(sa.update(JobSource).where(
                JobSource.provider == provider,
                JobSource.external_key.startswith(token + ":", autoescape=True),
            ).values(listed=JobSource.external_key.in_(keys)).execution_options(synchronize_session="fetch"))
            db.commit()
            results[token] = len(items)
        except (httpx.HTTPError, ValueError, SQLAlchemyError, RecursionError) as error:
            db.rollback()
            # Validation and database messages can contain whole job descriptions.
            log.warning("Board %s refresh failed (%s)", token, type(error).__name__)
            results[token] = None
    return results
