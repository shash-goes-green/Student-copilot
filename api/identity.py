"""GitHub sign-in for the single-process local API."""
import base64
import hashlib
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from threading import Lock
from urllib.parse import urlencode
from uuid import uuid4

import httpx
import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from database import LoginSession, User, Role, TargetRole, get_session

router = APIRouter(prefix="/api/v1")
ORIGIN = os.getenv("WEB_ORIGIN", "http://localhost:3000")
CALLBACK = ORIGIN + "/api/v1/auth/github/callback"
COOKIE = dict(httponly=True, secure=True, samesite="lax", path="/")
SESSION = "__Host-student"
FLOW = "__Host-github"
LIFETIME = 7 * 86400
pending = {}
limits = {}
lock = Lock()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def limit(key, maximum):
    now = time.monotonic()
    with lock:
        for k in list(limits):
            if limits[k][0] <= now:
                del limits[k]
        end, count = limits.get(key, (now + 60, 0))
        if count >= maximum:
            raise HTTPException(429, "Try again later", headers={"Retry-After": "60"})
        limits[key] = (end, count + 1)


@router.get("/auth/github")
def login(request: Request):
    client_id = os.getenv("GITHUB_CLIENT_ID")
    if not client_id or not os.getenv("GITHUB_CLIENT_SECRET"):
        raise HTTPException(503, "GitHub login is not configured")
    limit(("start", request.client.host), 30)
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    browser = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    now = time.monotonic()
    with lock:
        for key in list(pending):
            if pending[key][0] <= now:
                del pending[key]
        pending[browser] = (now + 600, state, verifier)
    query = urlencode(dict(client_id=client_id, redirect_uri=CALLBACK, state=state,
                           scope="", code_challenge=challenge.decode().rstrip("="),
                           code_challenge_method="S256"))
    response = RedirectResponse("https://github.com/login/oauth/authorize?" + query, 302)
    response.set_cookie(FLOW, browser, max_age=600, **COOKIE)
    return response


def github_identity(code, verifier):
    try:
        with httpx.Client(timeout=8) as client:
            exchange = client.post("https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data=dict(client_id=os.environ["GITHUB_CLIENT_ID"],
                          client_secret=os.environ["GITHUB_CLIENT_SECRET"],
                          redirect_uri=CALLBACK, code=code, code_verifier=verifier))
            token = exchange.raise_for_status().json()["access_token"]
            if not isinstance(token, str) or not token:
                raise ValueError
            profile = client.get("https://api.github.com/user",
                headers={"Authorization": f"Bearer {token}"}).raise_for_status().json()
            uid, name = profile["id"], profile["login"]
            if type(uid) is not int or uid <= 0 or not isinstance(name, str) or not name:
                raise ValueError
            return uid, name
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise HTTPException(502, "GitHub sign-in failed") from None


@router.get("/auth/github/callback")
def callback(request: Request, state: str = "", code: str = "", db: Session = Depends(get_session)):
    with lock:
        flow = pending.pop(request.cookies.get(FLOW), None)
    if not flow or flow[0] <= time.monotonic() or not secrets.compare_digest(flow[1].encode(), state.encode()):
        raise HTTPException(400, "Invalid or expired login")
    if not code or len(code) > 512:
        raise HTTPException(400, "GitHub authorization cancelled")
    uid, name = github_identity(code, flow[2])
    limit(("account", uid), 10)
    user = db.scalar(sa.select(User).where(User.github_id == uid))
    if user is None:
        user = User(id=uuid4(), github_id=uid)
        db.add(user)
    user.login = name
    db.flush()
    now = datetime.now(timezone.utc)
    old = request.cookies.get(SESSION)
    if old:
        db.execute(sa.update(LoginSession).where(LoginSession.token_hash == digest(old),
                   LoginSession.revoked_at.is_(None)).values(revoked_at=now))
    raw = secrets.token_urlsafe(32)
    db.add(LoginSession(id=uuid4(), user_id=user.id, token_hash=digest(raw),
                        expires_at=now + timedelta(seconds=LIFETIME)))
    db.commit()
    response = RedirectResponse(ORIGIN + "/dashboard", 302)
    response.delete_cookie(FLOW, **COOKIE)
    response.set_cookie(SESSION, raw, max_age=LIFETIME, **COOKIE)
    return response


def authenticated(request: Request, db: Session = Depends(get_session)):
    raw = request.cookies.get(SESSION, "")
    if not raw:
        raise HTTPException(401, "Sign in first")
    current = db.scalar(sa.select(LoginSession).where(
        LoginSession.token_hash == digest(raw), LoginSession.revoked_at.is_(None),
        LoginSession.expires_at > datetime.now(timezone.utc)))
    if not current:
        raise HTTPException(401, "Session expired")
    csrf = digest("csrf:" + raw)
    if request.method != "GET":
        supplied = request.headers.get("x-csrf-token", "")
        if request.headers.get("origin") != ORIGIN or not secrets.compare_digest(csrf.encode(), supplied.encode()):
            raise HTTPException(403, "Invalid request origin or CSRF token")
    return current, csrf


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    degree: str | None = Field(None, min_length=1, max_length=100)
    grad_year: int | None = Field(None, ge=1900, le=2100)
    location: str | None = Field(None, min_length=1, max_length=120)
    role: str | None = Field(None, min_length=1, max_length=120)
    target_roles: list[str] = Field(default_factory=list, min_length=1, max_length=5)


def preferences(db, user_id):
    return db.scalars(sa.select(TargetRole.name).where(
        TargetRole.user_id == user_id).order_by(TargetRole.priority)).all()


def save_roles(db, user, titles):
    catalog = {label.casefold(): role for role in db.scalars(sa.select(Role))
               for label in [role.name, *role.aliases]}
    choices = {}
    for title in titles:
        clean = " ".join(title.split())
        if not clean or len(clean) > 120 or "\x00" in clean:
            raise HTTPException(422, "Enter a role between 1 and 120 characters")
        standard = catalog.get(clean.casefold())
        name = standard.name if standard else clean
        key = name.casefold()
        if key in choices:
            raise HTTPException(422, "Choose distinct roles")
        choices[key] = TargetRole(id=uuid4(), user_id=user.id, name=name, name_key=key,
            priority=len(choices)+1, role_id=standard.id if standard else None)
    db.execute(sa.delete(TargetRole).where(TargetRole.user_id == user.id))
    db.add_all(choices.values())
    user.role = next(iter(choices.values())).name if choices else None


@router.get("/me")
def me(auth=Depends(authenticated), db: Session = Depends(get_session)):
    current, csrf = auth
    user = db.get(User, current.user_id)
    options = [dict(name=r.name, aliases=r.aliases)
               for r in db.scalars(sa.select(Role).order_by(Role.name))]
    return dict(id=user.id, login=user.login, csrf_token=csrf, degree=user.degree,
                grad_year=user.grad_year, location=user.location, role=user.role,
                target_roles=preferences(db, user.id), role_options=options)


@router.patch("/me")
def update(profile: Profile, auth=Depends(authenticated), db: Session = Depends(get_session)):
    user = db.get(User, auth[0].user_id, with_for_update=True)
    changes = profile.model_dump(exclude_unset=True)
    if "target_roles" in changes:
        if "role" in changes:
            raise HTTPException(422, "Use one role format")
        save_roles(db, user, changes.pop("target_roles"))
    elif "role" in changes:
        legacy = changes.pop("role")
        if legacy != user.role:
            if len(preferences(db, user.id)) > 1:
                raise HTTPException(409, "Update the full role list")
            save_roles(db, user, [legacy] if legacy else [])
    for key, value in changes.items():
        setattr(user, key, value)
    db.commit()
    return me(auth, db)


@router.post("/logout", status_code=204)
def logout(request: Request, auth=Depends(authenticated), db: Session = Depends(get_session)):
    if not request.headers.get("idempotency-key"):
        raise HTTPException(400, "Missing idempotency key")
    auth[0].revoked_at = datetime.now(timezone.utc)
    db.commit()
    response = Response(status_code=204)
    response.delete_cookie(SESSION, **COOKIE)
    return response
