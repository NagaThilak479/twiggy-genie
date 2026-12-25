"""Genie AI Agent REST and SSE streaming endpoints."""

from __future__ import annotations

import json
import queue
import threading
from typing import List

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
    return run_genie_turn(
        db=db,
        user=current_user,
        message=payload.message,
        session_id=payload.session_id,
        confirm_high_value=payload.confirm_high_value,
    )


@router.post("/chat/stream")
def chat_stream(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    """Server-Sent Events streaming endpoint for Genie responses and live tool trace."""
    user_id = current_user.id
    q: "queue.Queue[tuple[str, dict] | None]" = queue.Queue()

    def _emit(event: str, data: dict) -> None:
        q.put((event, data))

    def _worker() -> None:
        try:
            with SessionLocal() as db:
                user = db.get(User, user_id)
                if not user:
                    q.put(("error", {"message": "User not found"}))
                    return
                run_genie_turn(
                    db=db,
                    user=user,
                    message=payload.message,
                    session_id=payload.session_id,
                    confirm_high_value=payload.confirm_high_value,
                    on_event=_emit,
                )
        except Exception as exc:
            q.put(("error", {"message": str(exc)}))
        finally:
            q.put(None)

    threading.Thread(target=_worker, daemon=True).start()

    def _event_gen():
        yield ": connected\n\n"
        while True:
            try:
                item = q.get(timeout=15.0)
            except queue.Empty:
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
