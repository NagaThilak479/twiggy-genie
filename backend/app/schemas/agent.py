"""Genie conversational agent schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ToolTraceItem(BaseModel):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result_summary: str = ""
    ok: bool = True
    latency_ms: float = 0.0
    raw_result: Optional[dict[str, Any]] = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[str] = None
    confirm_high_value: bool = False
    client_request_id: Optional[str] = Field(default=None, max_length=80)


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ChatSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[ChatMessageOut] = Field(default_factory=list)


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    provider: str
    requested_provider: Optional[str] = None
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    tool_trace: List[ToolTraceItem] = Field(default_factory=list)
    recommended_restaurants: List[dict[str, Any]] = Field(default_factory=list)
    recommended_dishes: List[dict[str, Any]] = Field(default_factory=list)
    cart: Optional[dict[str, Any]] = None
    order_preview: Optional[dict[str, Any]] = None
    active_order: Optional[dict[str, Any]] = None
    updated_user: Optional[dict[str, Any]] = None
    active_budget: Optional[float] = None
    needs_clarification: bool = False
    requires_confirmation: bool = False
    requires_high_value_confirmation: bool = False
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
