"""Authenticated Live Testing & Observability REST + SSE endpoints."""

from __future__ import annotations

import json
import queue
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import get_current_user
from app.config import get_settings
from app.database import get_db
from app.models.entities import MonitoringRun, User
from app.observability.events import ObservabilityEvent, hub
from app.observability.runner import (
    EVAL_GROUPS,
    cancel_evaluation_run,
    load_dataset_intents,
    start_evaluation_run,
)

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])


class StartRunRequest(BaseModel):
    mode: str = Field(..., pattern="^(single|group|full)$")
    provider: str = Field(default="local", pattern="^(local|gemini|openai|anthropic)$")
    model: Optional[str] = Field(default=None, max_length=120)
    intent_id: Optional[int] = Field(default=None, ge=1, le=40)
    group_name: Optional[str] = Field(default=None, max_length=64)
    custom_prompt: Optional[str] = Field(default=None, max_length=2000)
    custom_profile: Optional[Dict[str, Any]] = None


class RunSummaryOut(BaseModel):
    id: str
    mode: str
    group_name: Optional[str] = None
    requested_provider: str
    requested_model: Optional[str] = None
    status: str
    total_tests: int
    completed_tests: int
    summary: Dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


def _serialize_run(r: MonitoringRun) -> RunSummaryOut:
    return RunSummaryOut(
        id=r.id,
        mode=r.mode,
        group_name=r.group_name,
        requested_provider=r.requested_provider,
        requested_model=r.requested_model,
        status=r.status,
        total_tests=r.total_tests,
        completed_tests=r.completed_tests,
        summary=r.summary_json or {},
        created_at=r.created_at.isoformat() + "Z",
        updated_at=r.updated_at.isoformat() + "Z",
    )


@router.get("/config")
def get_monitoring_config(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """Return available providers (NEVER keys), default model, groups, and intents."""
    s = get_settings()
    intents = load_dataset_intents()
    return {
        "active_provider": s.active_llm_provider(),
        "default_model": s.llm_model or "",
        "providers": [
            {"id": "local", "label": "Local Rule Engine", "configured": True, "default_model": "local_rule_engine"},
            {"id": "gemini", "label": "Google Gemini", "configured": bool(s.gemini_api_key), "default_model": s.llm_model if s.active_llm_provider() == "gemini" else "gemini-2.0-flash"},
            {"id": "openai", "label": "OpenAI GPT", "configured": bool(s.openai_api_key), "default_model": "gpt-4o-mini"},
            {"id": "anthropic", "label": "Anthropic Claude", "configured": bool(s.anthropic_api_key), "default_model": "claude-3-5-sonnet-20241022"},
        ],
        "groups": [
            {"id": gid, "label": info["label"], "count": len(info["intent_ids"]), "intent_ids": info["intent_ids"]}
            for gid, info in EVAL_GROUPS.items()
        ],
        "intents": [
            {
                "id": i["id"],
                "text": i["text"],
                "city": i["profile"].get("city"),
                "diet": i["profile"].get("diet"),
                "allergens": i["profile"].get("allergens", []),
                "budget": i["profile"].get("budget"),
                "expect": i.get("expect", {}),
            }
            for i in intents
        ],
    }


@router.get("/runs", response_model=List[RunSummaryOut])
def list_runs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[RunSummaryOut]:
    rows = db.scalars(
        select(MonitoringRun)
        .where(MonitoringRun.owner_user_id == current_user.id)
        .order_by(MonitoringRun.created_at.desc())
        .limit(25)
    ).all()
    return [_serialize_run(r) for r in rows]


@router.get("/runs/{run_id}", response_model=RunSummaryOut)
def get_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RunSummaryOut:
    run = db.get(MonitoringRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Monitoring run not found.")
    if run.owner_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to access this monitoring run.")
    return _serialize_run(run)


@router.post("/runs/start", response_model=RunSummaryOut, status_code=status.HTTP_201_CREATED)
def start_run(
    payload: StartRunRequest,
    current_user: User = Depends(get_current_user),
) -> RunSummaryOut:
    if current_user.role not in {"developer", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only developer or admin accounts can start evaluation runs.",
        )
    try:
        run_row = start_evaluation_run(
            owner_user_id=current_user.id,
            mode=payload.mode,
            requested_provider=payload.provider,
            requested_model=payload.model,
            intent_id=payload.intent_id,
            group_name=payload.group_name,
            custom_prompt=payload.custom_prompt,
            custom_profile=payload.custom_profile,
        )
        return _serialize_run(run_row)
    except RuntimeError as exc:
        if str(exc) == "evaluation_already_running":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another evaluation run is currently executing. Wait for it to finish or cancel it.",
            )
        raise HTTPException(status_code=500, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/runs/{run_id}/cancel")
def cancel_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    run = db.get(MonitoringRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Monitoring run not found.")
    if run.owner_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to cancel this run.")
    cancelled = cancel_evaluation_run(run_id)
    return {"run_id": run_id, "cancel_requested": cancelled}


@router.get("/runs/{run_id}/events", response_model=List[ObservabilityEvent])
def get_run_events(
    run_id: str,
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=2000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ObservabilityEvent]:
    run = db.get(MonitoringRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Monitoring run not found.")
    if run.owner_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view events for this run.")
    return hub.fetch_since(owner_user_id=current_user.id, run_id=run_id, after_id=after_id, limit=limit)


@router.get("/live/events", response_model=List[ObservabilityEvent])
def get_live_events(
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
) -> List[ObservabilityEvent]:
    return hub.fetch_since(owner_user_id=current_user.id, run_id="live", after_id=after_id, limit=limit)


def _sse_stream(owner_user_id: str, run_id: str, after_id: int):
    last_seen = after_id
    sub_q = hub.subscribe(owner_user_id, run_id)

    def _gen():
        nonlocal last_seen
        try:
            # Flush an immediate SSE frame so browsers & proxies transition to CONNECTED instantly
            yield ": connected\n\n"
            # First replay any missed persisted events strictly > after_id
            for ev in hub.fetch_since(owner_user_id=owner_user_id, run_id=run_id, after_id=last_seen, limit=500):
                if ev.id > last_seen:
                    last_seen = ev.id
                    yield f"id: {ev.id}\nevent: {ev.event_type}\ndata: {json.dumps(ev.model_dump(), ensure_ascii=False)}\n\n"

            while True:
                try:
                    ev = sub_q.get(timeout=15.0)
                    if ev.id > last_seen:
                        last_seen = ev.id
                        yield f"id: {ev.id}\nevent: {ev.event_type}\ndata: {json.dumps(ev.model_dump(), ensure_ascii=False)}\n\n"
                except queue.Empty:
                    yield ": keepalive\n\n"
        finally:
            hub.unsubscribe(sub_q)

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _resolve_after_id(after_id: int, last_event_id: Optional[str]) -> int:
    if after_id > 0:
        return after_id
    if last_event_id:
        try:
            return max(0, int(last_event_id.strip()))
        except ValueError:
            return 0
    return 0


@router.get("/runs/{run_id}/stream")
def stream_run_events(
    run_id: str,
    after_id: int = Query(default=0, ge=0),
    last_event_id: Optional[str] = Header(default=None, alias="Last-Event-ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.get(MonitoringRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Monitoring run not found.")
    if run.owner_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to stream events for this run.")
    return _sse_stream(current_user.id, run_id, _resolve_after_id(after_id, last_event_id))


@router.get("/live/stream")
def stream_live_events(
    after_id: int = Query(default=0, ge=0),
    last_event_id: Optional[str] = Header(default=None, alias="Last-Event-ID"),
    current_user: User = Depends(get_current_user),
):
    return _sse_stream(current_user.id, "live", _resolve_after_id(after_id, last_event_id))
