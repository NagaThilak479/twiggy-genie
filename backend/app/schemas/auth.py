"""Authentication and user profile schemas."""

from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

DietType = Literal["veg", "nonveg", "jain", "eggetarian"]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(default="Twiggy User", min_length=1, max_length=120)
    address: str = Field(default="", max_length=500)
    city: str = Field(default="Bengaluru", min_length=1, max_length=80)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    diet: DietType = "nonveg"
    allergens: List[str] = Field(default_factory=list)
    budget: Optional[float] = Field(default=None, gt=0)

    @field_validator("diet", mode="before")
    @classmethod
    def normalize_diet(cls, v: str) -> str:
        if isinstance(v, str):
            val = v.strip().lower()
            if val == "egg":
                return "eggetarian"
            return val
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str
    address: str
    city: str
    lat: Optional[float] = None
    lng: Optional[float] = None
    diet: str
    allergens: List[str]
    budget: Optional[float] = None
    role: str = "customer"
    created_at: datetime


class UserProfileUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    address: Optional[str] = Field(default=None, max_length=500)
    city: Optional[str] = Field(default=None, min_length=1, max_length=80)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    diet: Optional[DietType] = None
    allergens: Optional[List[str]] = None
    budget: Optional[float] = Field(default=None, gt=0)

    @field_validator("diet", mode="before")
    @classmethod
    def normalize_diet(cls, v):
        if isinstance(v, str):
            val = v.strip().lower()
            if val == "egg":
                return "eggetarian"
            return val
        return v


class TokenResponse(BaseModel):
    access_token: str
    token: str
    token_type: str = "bearer"
    user: UserProfileOut


class EvalTokenRequest(BaseModel):
    """Exact automated evaluation contract for POST /api/eval/token."""

    diet: DietType = "nonveg"
    allergens: List[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=1, max_length=80)
    budget: Optional[float] = Field(default=None, gt=0)
    address: Optional[str] = Field(default=None, max_length=500)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("diet", mode="before")
    @classmethod
    def normalize_diet(cls, v: str) -> str:
        if isinstance(v, str):
            val = v.strip().lower()
            if val == "egg":
                return "eggetarian"
            if val == "vegetarian":
                return "veg"
            if val == "non-veg" or val == "non_veg":
                return "nonveg"
            return val
        return v


class EvalTokenResponse(BaseModel):
    token: str
