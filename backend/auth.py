"""Emergent-managed Google Auth helpers.
REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import Cookie, Header, HTTPException, Request

log = logging.getLogger("auth")

EMERGENT_SESSION_DATA_URL = (
    "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"
)


async def exchange_session_id(session_id: str) -> dict:
    """Call Emergent auth endpoint from the backend to exchange session_id."""
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(EMERGENT_SESSION_DATA_URL, headers={"X-Session-ID": session_id})
    if r.status_code != 200:
        log.warning("session-data failed %s: %s", r.status_code, r.text[:200])
        raise HTTPException(status_code=401, detail="invalid or expired session_id")
    return r.json()


async def upsert_user_and_session(db, user_data: dict) -> tuple[dict, str, datetime]:
    """Upsert user by email, create a new session doc. Returns (user, token, expiry)."""
    email = user_data["email"]
    now = datetime.now(timezone.utc)
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    if existing:
        user_id = existing["user_id"]
        await db.users.update_one(
            {"user_id": user_id},
            {"$set": {
                "name": user_data.get("name") or existing.get("name"),
                "picture": user_data.get("picture") or existing.get("picture"),
            }},
        )
    else:
        user_id = f"user_{uuid.uuid4().hex[:12]}"
        await db.users.insert_one({
            "user_id": user_id,
            "email": email,
            "name": user_data.get("name") or "",
            "picture": user_data.get("picture"),
            "created_at": now,
        })
    session_token = user_data["session_token"]
    expires_at = now + timedelta(days=7)
    # Prune expired sessions for this user to keep the collection tidy.
    await db.user_sessions.delete_many({
        "user_id": user_id,
        "expires_at": {"$lt": now},
    })
    await db.user_sessions.insert_one({
        "user_id": user_id,
        "session_token": session_token,
        "expires_at": expires_at,
        "created_at": now,
    })
    user = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    return user, session_token, expires_at


async def resolve_user(
    request: Request,
    session_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
) -> dict:
    """Auth dependency for FastAPI. Reads session_token from cookie first, then Bearer."""
    db = request.app.state.db
    token = session_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="not authenticated")
    sess = await db.user_sessions.find_one({"session_token": token}, {"_id": 0})
    if not sess:
        raise HTTPException(status_code=401, detail="not authenticated")
    exp = sess["expires_at"]
    if isinstance(exp, str):
        exp = datetime.fromisoformat(exp)
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="session expired")
    user = await db.users.find_one({"user_id": sess["user_id"]}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="user missing")
    return user
