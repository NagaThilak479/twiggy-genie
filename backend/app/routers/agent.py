"""Genie AI Agent REST and SSE streaming endpoints."""

from __future__ import annotations

import json
import queue
import threading
import time
from collections import OrderedDict
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth.security import get_current_user
from app.database import SessionLocal, get_db
from app.models.entities import ChatSession, User
from app.schemas.agent import ChatRequest, ChatResponse, ChatSessionOut
from app.agent.genie import run_genie_turn
from app.services.context import get_contextual_suggestions

router = APIRouter(prefix="/api/agent", tags=["agent"])

CHAT_STREAM_DEADLINE_SECONDS = 45.0
_IDEMPOTENCY_TTL_SECONDS = 600.0
_IDEMPOTENCY_MAX_ENTRIES = 512
_idempotency_lock = threading.Lock()
_idempotency_cache: "OrderedDict[tuple[str, str], dict[str, Any]]" = OrderedDict()


def _prune_idempotency_locked(now: float) -> None:
    stale = [k for k, v in _idempotency_cache.items() if now - v["ts"] > _IDEMPOTENCY_TTL_SECONDS]
    for k in stale:
        _idempotency_cache.pop(k, None)
    while len(_idempotency_cache) > _IDEMPOTENCY_MAX_ENTRIES:
        _idempotency_cache.popitem(last=False)


def _begin_idempotent_request(user_id: str, client_request_id: Optional[str]) -> tuple[str, Optional[dict[str, Any]]]:
    """Claim (user_id, client_request_id) or report 'done' (cached response) / 'running'."""
    req_id = (client_request_id or "").strip()
    if not req_id:
        return "proceed", None
    key = (user_id, req_id)
    now = time.monotonic()
    with _idempotency_lock:
        _prune_idempotency_locked(now)
        existing = _idempotency_cache.get(key)
        if existing is not None:
            if existing["status"] == "done" and existing["response"] is not None:
                return "done", existing["response"]
            if existing["status"] == "running":
                return "running", None
        _idempotency_cache[key] = {"status": "running", "response": None, "ts": now}
        return "proceed", None


def _finish_idempotent_request(user_id: str, client_request_id: Optional[str], response_data: Optional[dict[str, Any]]) -> None:
    req_id = (client_request_id or "").strip()
    if not req_id:
        return
    key = (user_id, req_id)
    with _idempotency_lock:
        if response_data is not None:
            _idempotency_cache[key] = {"status": "done", "response": response_data, "ts": time.monotonic()}
        else:
            # Release slot only if no completed response is cached so safe retries can run
            existing = _idempotency_cache.get(key)
            if existing is not None and existing["status"] == "running":
                _idempotency_cache.pop(key, None)


def _reset_idempotency_cache() -> None:
    with _idempotency_lock:
        _idempotency_cache.clear()


@router.get("/suggestions")
def suggestions(current_user: User = Depends(get_current_user)):
    """Lightweight IST time-of-day and live city weather contextual suggestions."""
    return get_contextual_suggestions(city=current_user.city, diet=current_user.diet)


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatResponse:
    state, cached = _begin_idempotent_request(current_user.id, payload.client_request_id)
    if state == "done" and cached is not None:
        return ChatResponse.model_validate(cached)
    if state == "running":
        raise HTTPException(
            status_code=409,
            detail="This request is still finishing. Please check your cart before retrying.",
        )

    completed_data: Optional[dict[str, Any]] = None
    try:
        res = run_genie_turn(
            db=db,
            user=current_user,
            message=payload.message,
            session_id=payload.session_id,
            confirm_high_value=payload.confirm_high_value,
        )
        completed_data = res.model_dump(mode="json")
        return res
    finally:
        _finish_idempotent_request(current_user.id, payload.client_request_id, completed_data)


@router.post("/chat/stream")
def chat_stream(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    """Server-Sent Events streaming endpoint for Genie responses and live tool trace."""
    user_id = current_user.id
    client_req_id = payload.client_request_id
    state, cached = _begin_idempotent_request(user_id, client_req_id)

    if state == "done" and cached is not None:
        def _cached_gen():
            yield ": connected\n\n"
            yield f"event: done\ndata: {json.dumps(cached, ensure_ascii=False)}\n\n"
        return StreamingResponse(
            _cached_gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )

    if state == "running":
        def _busy_gen():
            yield ": connected\n\n"
            yield 'event: error\ndata: {"message": "This request is still finishing. Please check your cart before retrying."}\n\n'
        return StreamingResponse(
            _busy_gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )

    q: "queue.Queue[tuple[str, dict] | None]" = queue.Queue()

    def _emit(event: str, data: dict) -> None:
        q.put((event, data))

    def _worker() -> None:
        completed_data: Optional[dict[str, Any]] = None
        try:
            with SessionLocal() as db:
                user = db.get(User, user_id)
                if not user:
                    q.put(("error", {"message": "User not found"}))
                    return
                res = run_genie_turn(
                    db=db,
                    user=user,
                    message=payload.message,
                    session_id=payload.session_id,
                    confirm_high_value=payload.confirm_high_value,
                    on_event=_emit,
                )
                completed_data = res.model_dump(mode="json")
        except Exception as exc:
            q.put(("error", {"message": str(exc)}))
        finally:
            _finish_idempotent_request(user_id, client_req_id, completed_data)
            q.put(None)

    threading.Thread(target=_worker, daemon=True).start()

    def _event_gen():
        deadline = time.monotonic() + CHAT_STREAM_DEADLINE_SECONDS
        yield ": connected\n\n"
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                yield 'event: error\ndata: {"message": "Request timed out. Please try again."}\n\n'
                break
            try:
                item = q.get(timeout=min(15.0, remaining))
            except queue.Empty:
                if time.monotonic() >= deadline:
                    yield 'event: error\ndata: {"message": "Request timed out. Please try again."}\n\n'
                    break
                yield ": keepalive\n\n"
                continue
            if item is None:
                break
            event, data = item
            yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions", response_model=List[ChatSessionOut])
def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ChatSessionOut]:
    sessions = db.scalars(
        select(ChatSession)
        .options(joinedload(ChatSession.messages))
        .where(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.updated_at.desc())
    ).unique().all()
    return [ChatSessionOut.model_validate(s) for s in sessions]


@router.get("/sessions/{session_id}", response_model=ChatSessionOut)
def get_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionOut:
    sess = db.scalar(
        select(ChatSession)
        .options(joinedload(ChatSession.messages))
        .where(ChatSession.id == session_id, ChatSession.user_id == current_user.id)
    )
    if not sess:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    return ChatSessionOut.model_validate(sess)
