"""User registration, authentication, and session management."""
from __future__ import annotations

import secrets
from datetime import timedelta

from fastapi import Depends, HTTPException, Query, Request as FastAPIRequest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.database.session import get_db
from app.models.entities import User, UserSession, utcnow

SESSION_COOKIE = "nr_session"
SESSION_TTL_DAYS = 7


def register_user(db: Session, name: str, email: str, password: str) -> User:
    clean_name = name.strip()
    clean_email = email.strip().lower()
    if len(clean_name) < 2:
        raise HTTPException(422, detail="Name must be at least 2 characters.")
    if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise HTTPException(422, detail="Enter a valid email address.")
    if len(password) < 6:
        raise HTTPException(422, detail="Password must be at least 6 characters.")
    if db.scalar(select(User).where(User.email == clean_email)):
        raise HTTPException(409, detail="An account with this email already exists. Please sign in.")
    user = User(name=clean_name, email=clean_email, password_hash=hash_password(password), is_demo=False)
    db.add(user)
    db.flush()
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(422, detail="Enter a valid email address.")
    user = db.scalar(select(User).where(User.email == clean_email))
    if not user or user.is_demo:
        raise HTTPException(401, detail="Account not found. Please register first.")
    if not verify_password(password, user.password_hash):
        raise HTTPException(401, detail="Incorrect password.")
    return user


def create_demo_user(db: Session) -> User:
    """Create an isolated ephemeral demo account so demo sessions never share data."""
    tag = secrets.token_hex(6)
    user = User(name="Demo Researcher", email=f"demo_{tag}@neuroroute.local", password_hash=None, is_demo=True)
    db.add(user)
    db.flush()
    return user


def create_session(db: Session, user_id: int) -> str:
    raw = new_session_token()
    sess = UserSession(
        user_id=user_id,
        token_hash=hash_token(raw),
        expires_at=utcnow() + timedelta(days=SESSION_TTL_DAYS),
    )
    db.add(sess)
    db.flush()
    return raw


def extract_token(request: FastAPIRequest, token: str | None = None) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        val = auth[7:].strip()
        if val:
            return val
    cookie_tok = request.cookies.get(SESSION_COOKIE)
    if cookie_tok:
        return cookie_tok
    if token:
        return token
    return None


def get_user_from_token(db: Session, raw_token: str | None) -> User | None:
    if not raw_token:
        return None
    sess = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(raw_token)))
    if not sess or sess.revoked_at is not None or sess.expires_at <= utcnow():
        return None
    return db.get(User, sess.user_id)


def revoke_session(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    sess = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(raw_token)))
    if sess and sess.revoked_at is None:
        sess.revoked_at = utcnow()


def require_user(
    request: FastAPIRequest,
    token: str | None = Query(None),
    db: Session = Depends(get_db),
) -> User:
    raw = extract_token(request, token)
    user = get_user_from_token(db, raw)
    if not user:
        raise HTTPException(401, detail="Authentication required. Please sign in.")
    return user
