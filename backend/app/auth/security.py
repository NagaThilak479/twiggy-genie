"""Authentication, password hashing, and JWT utilities."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import RevokedToken, User

bearer_scheme = HTTPBearer(auto_error=False)

# Fast in-memory revocation cache synchronized with RevokedToken table
_revoked_lock = threading.Lock()
_revoked_cache: Dict[str, datetime] = {}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def reset_revocation_cache() -> None:
    with _revoked_lock:
        _revoked_cache.clear()


def revoke_token_jti(jti: str, expires_at: datetime, user_id: Optional[str], db: Session) -> None:
    """Persist token revocation in DB and update in-memory cache immediately."""
    exp_naive = expires_at.astimezone(timezone.utc).replace(tzinfo=None) if expires_at.tzinfo else expires_at
    if not db.get(RevokedToken, jti):
        db.add(RevokedToken(jti=jti, user_id=user_id, expires_at=exp_naive, revoked_at=_utcnow()))
        db.commit()
    now = _utcnow()
    with _revoked_lock:
        expired_keys = [k for k, v in _revoked_cache.items() if v <= now]
        for k in expired_keys:
            _revoked_cache.pop(k, None)
        _revoked_cache[jti] = exp_naive


def is_token_revoked(jti: Optional[str], db: Session) -> bool:
    if not jti:
        return False
    now = _utcnow()
    with _revoked_lock:
        exp = _revoked_cache.get(jti)
        if exp is not None:
            if exp > now:
                return True
            _revoked_cache.pop(jti, None)
    row = db.get(RevokedToken, jti)
    if row is not None and row.expires_at > now:
        with _revoked_lock:
            _revoked_cache[jti] = row.expires_at
        return True
    return False


def hash_password(password: str) -> str:
    pw_bytes = password.encode("utf-8")
    return bcrypt.hashpw(pw_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, email: Optional[str] = None, expires_minutes: Optional[int] = None) -> str:
    settings = get_settings()
    ttl = expires_minutes if expires_minutes is not None else settings.jwt_expire_minutes
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    if email:
        payload["email"] = email
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp"]},
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def resolve_user_from_token(token: str, db: Session) -> User:
    from sqlalchemy import select

    payload = decode_access_token(token)
    jti = payload.get("jti")
    user_id = payload.get("sub")
    if not isinstance(user_id, str) or not user_id.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    now = _utcnow()
    # Fast in-memory revocation cache hit rejects immediately without hitting DB
    if jti:
        with _revoked_lock:
            cached_exp = _revoked_cache.get(jti)
            if cached_exp is not None:
                if cached_exp > now:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Token has been revoked. Please sign in again.",
                        headers={"WWW-Authenticate": "Bearer"},
                    )
                _revoked_cache.pop(jti, None)

        # Single SQL round-trip: fetch User and active RevokedToken row together
        stmt = (
            select(User, RevokedToken)
            .outerjoin(
                RevokedToken,
                (RevokedToken.jti == jti) & (RevokedToken.expires_at > now),
            )
            .where(User.id == user_id)
        )
        row = db.execute(stmt).first()
        user = row[0] if row else None
        revoked_row = row[1] if row else None
        if revoked_row is not None:
            with _revoked_lock:
                _revoked_cache[jti] = revoked_row.expires_at
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has been revoked. Please sign in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
    else:
        user = db.get(User, user_id)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return resolve_user_from_token(credentials.credentials, db)
