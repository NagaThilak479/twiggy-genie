"""Authentication, profile, and automated evaluation token routers."""

from __future__ import annotations

import secrets
import uuid

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import (
    bearer_scheme,
    create_access_token,
    decode_access_token,
    get_current_user,
    hash_password,
    revoke_token_jti,
    verify_password,
)
from app.config import CITY_DEFAULT_COORDS, get_settings
from app.database import get_db
from app.guardrails.safety import normalize_allergens, normalize_diet
from app.models.entities import User
from app.schemas.auth import (
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileOut,
    UserProfileUpdate,
)

router = APIRouter(prefix="/api", tags=["auth"])


def _city_coords(city: str, lat: float | None, lng: float | None) -> tuple[float | None, float | None]:
    if lat is not None and lng is not None:
        return lat, lng
    for k, coords in CITY_DEFAULT_COORDS.items():
        if k.lower() == city.strip().lower():
            return coords
    return lat, lng


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    lat, lng = _city_coords(payload.city, payload.lat, payload.lng)
    assigned_role = "developer" if email in get_settings().developer_email_set else "customer"
    user = User(
        email=email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        address=payload.address.strip() or f"{payload.city.strip()} City Center",
        city=payload.city.strip(),
        lat=lat,
        lng=lng,
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        budget=payload.budget,
        is_eval_user=False,
        role=assigned_role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user_id=user.id, email=user.email)
    return TokenResponse(
        access_token=token,
        token=token,
        user=UserProfileOut.model_validate(user),
    )


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if email in get_settings().developer_email_set and user.role == "customer":
        user.role = "developer"
        db.commit()
        db.refresh(user)

    token = create_access_token(user_id=user.id, email=user.email)
    return TokenResponse(
        access_token=token,
        token=token,
        user=UserProfileOut.model_validate(user),
    )


@router.post("/auth/logout")
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Revoke the caller's current JWT immediately."""
    if credentials and credentials.credentials:
        payload = decode_access_token(credentials.credentials)
        jti = payload.get("jti")
        exp_ts = payload.get("exp")
        if jti and exp_ts:
            exp_dt = datetime.fromtimestamp(int(exp_ts), tz=timezone.utc)
            revoke_token_jti(jti=str(jti), expires_at=exp_dt, user_id=current_user.id, db=db)
    return {"ok": True, "message": "Signed out and token revoked."}


@router.get("/auth/me", response_model=UserProfileOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserProfileOut:
    return UserProfileOut.model_validate(current_user)


@router.get("/profile", response_model=UserProfileOut)
def get_profile(current_user: User = Depends(get_current_user)) -> UserProfileOut:
    return UserProfileOut.model_validate(current_user)


@router.put("/profile", response_model=UserProfileOut)
@router.patch("/profile", response_model=UserProfileOut)
def update_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileOut:
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.address is not None:
        current_user.address = payload.address.strip()
    if payload.city is not None:
        current_user.city = payload.city.strip()
        if payload.lat is None and payload.lng is None:
            current_user.lat, current_user.lng = _city_coords(current_user.city, None, None)
    if payload.lat is not None:
        current_user.lat = payload.lat
    if payload.lng is not None:
        current_user.lng = payload.lng
    if payload.diet is not None:
        current_user.diet = normalize_diet(payload.diet)
    if payload.allergens is not None:
        current_user.allergens = normalize_allergens(payload.allergens)
    if payload.budget is not None:
        current_user.budget = payload.budget

    db.commit()
    db.refresh(current_user)
    return UserProfileOut.model_validate(current_user)


@router.post("/eval/token", response_model=EvalTokenResponse)
def issue_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)) -> EvalTokenResponse:
    """CRITICAL AUTOMATED EVALUATION CONTRACT.

    Creates a fresh isolated user per call, saves the profile preferences,
    and returns {"token": "<jwt>"}.
    """
    uid = uuid.uuid4().hex
    city = payload.city.strip()
    lat, lng = _city_coords(city, payload.lat, payload.lng)
    user = User(
        id=f"eval_{uid[:24]}",
        email=f"eval-{uid}@twiggy-eval.local",
        name=f"Eval User {uid[:6]}",
        password_hash=hash_password(secrets.token_urlsafe(24)),
        address=(payload.address or f"{city} City Center").strip(),
        city=city,
        lat=lat,
        lng=lng,
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user_id=user.id, email=user.email)
    return EvalTokenResponse(token=token)
