"""Structured, redacted, run-isolated real-time observability event bus."""

from __future__ import annotations

import contextvars
import queue
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field
from sqlalchemy import select

# Context variables automatically attributing LLM, Genie, and MCP activity
current_run_id: contextvars.ContextVar[str] = contextvars.ContextVar("obs_run_id", default="live")
current_request_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("obs_request_id", default=None)
current_owner_user_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("obs_owner_user_id", default=None)
# Optional per-run LLM override so dashboard test runs never mutate global .env
current_llm_override: contextvars.ContextVar[Optional[Tuple[str, Optional[str]]]] = contextvars.ContextVar(
    "obs_llm_override", default=None
)

SENSITIVE_KEY_PATTERN = re.compile(
    r"(api[_-]?key|authorization|bearer|password|secret|jwt|cookie|x-goog-api-key|x-api-key|^(?:access_|refresh_|auth_|id_|session_)?token$)",
    re.IGNORECASE,
)

SECRET_VALUE_PATTERNS = [
    re.compile(r"AIza[A-Za-z0-9_\-]{16,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9\._\-]+", re.IGNORECASE),
    re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]*"),
    re.compile(r"cfm_[A-Za-z0-9_\-]{16,}"),
]


def _redact_string(value: str) -> str:
    out = value
    for pat in SECRET_VALUE_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    if len(out) > 2000:
        out = out[:2000] + "...[truncated]"
    return out


def redact_sensitive(obj: Any, depth: int = 0) -> Any:
    """Recursively scrub secrets, tokens, keys, and passwords from event payloads."""
    if depth > 8:
        return "[truncated]"
    if obj is None or isinstance(obj, (bool, int, float)):
        return obj
    if isinstance(obj, str):
        return _redact_string(obj)
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            ks = str(k)
            if SENSITIVE_KEY_PATTERN.search(ks):
                cleaned[ks] = "[REDACTED]"
            else:
                cleaned[ks] = redact_sensitive(v, depth + 1)
        return cleaned
    if isinstance(obj, (list, tuple)):
        return [redact_sensitive(i, depth + 1) for i in obj[:50]]
    return _redact_string(str(obj))


class ObservabilityEvent(BaseModel):
    id: int
    run_id: str
    request_id: str
    owner_user_id: str
    event_type: str
    severity: str = "info"  # info | success | warning | error
    timestamp: str
    payload: Dict[str, Any] = Field(default_factory=dict)


def new_request_id() -> str:
    return f"req_{uuid.uuid4().hex[:12]}"


class _ObservabilityHub:
    """Thread-safe pub/sub + SQLAlchemy persistence for monitoring events."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subscribers: List[Tuple[str, str, "queue.Queue[ObservabilityEvent]"]] = []

    def emit(
        self,
        event_type: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        severity: str = "info",
        run_id: Optional[str] = None,
        request_id: Optional[str] = None,
        owner_user_id: Optional[str] = None,
    ) -> Optional[ObservabilityEvent]:
        owner = owner_user_id or current_owner_user_id.get()
        if not owner:
            # Never emit unowned events (strict multi-user isolation)
            return None

        rid = run_id or current_run_id.get() or "live"
        req_id = request_id or current_request_id.get() or "req_system"
        clean_payload = redact_sensitive(payload or {})
        now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
        ts_iso = now_dt.replace(tzinfo=timezone.utc).isoformat()

        try:
            from app.database import SessionLocal
            from app.models.entities import MonitoringEvent

            with SessionLocal() as db:
                row = MonitoringEvent(
                    run_id=rid,
                    owner_user_id=owner,
                    request_id=req_id,
                    event_type=event_type,
                    severity=severity,
                    payload_json=clean_payload,
                    created_at=now_dt,
                )
                db.add(row)
                db.commit()
                db.refresh(row)
                event_id = int(row.id)
        except Exception:
            # Observability must never break core commerce/auth requests
            return None

        ev = ObservabilityEvent(
            id=event_id,
            run_id=rid,
            request_id=req_id,
            owner_user_id=owner,
            event_type=event_type,
            severity=severity,
            timestamp=ts_iso,
            payload=clean_payload,
        )

        with self._lock:
            alive: List[Tuple[str, str, "queue.Queue[ObservabilityEvent]"]] = []
            for sub_owner, sub_run, q in self._subscribers:
                if sub_owner == owner and sub_run == rid:
                    try:
                        q.put_nowait(ev)
                    except queue.Full:
                        pass
                alive.append((sub_owner, sub_run, q))
            self._subscribers = alive
        return ev

    def subscribe(self, owner_user_id: str, run_id: str) -> "queue.Queue[ObservabilityEvent]":
        q: "queue.Queue[ObservabilityEvent]" = queue.Queue(maxsize=500)
        with self._lock:
            self._subscribers.append((owner_user_id, run_id, q))
        return q

    def unsubscribe(self, q: "queue.Queue[ObservabilityEvent]") -> None:
        with self._lock:
            self._subscribers = [item for item in self._subscribers if item[2] is not q]

    def fetch_since(
        self,
        owner_user_id: str,
        run_id: str,
        after_id: int = 0,
        limit: int = 500,
    ) -> List[ObservabilityEvent]:
        from app.database import SessionLocal
        from app.models.entities import MonitoringEvent

        with SessionLocal() as db:
            rows = db.scalars(
                select(MonitoringEvent)
                .where(
                    MonitoringEvent.owner_user_id == owner_user_id,
                    MonitoringEvent.run_id == run_id,
                    MonitoringEvent.id > after_id,
                )
                .order_by(MonitoringEvent.id.asc())
                .limit(max(1, min(limit, 2000)))
            ).all()
        return [
            ObservabilityEvent(
                id=int(r.id),
                run_id=r.run_id,
                request_id=r.request_id,
                owner_user_id=r.owner_user_id,
                event_type=r.event_type,
                severity=r.severity,
                timestamp=r.created_at.replace(tzinfo=timezone.utc).isoformat(),
                payload=r.payload_json or {},
            )
            for r in rows
        ]


hub = _ObservabilityHub()


def emit_event(
    event_type: str,
    payload: Optional[Dict[str, Any]] = None,
    *,
    severity: str = "info",
    run_id: Optional[str] = None,
    request_id: Optional[str] = None,
    owner_user_id: Optional[str] = None,
) -> Optional[ObservabilityEvent]:
    return hub.emit(
        event_type,
        payload,
        severity=severity,
        run_id=run_id,
        request_id=request_id,
        owner_user_id=owner_user_id,
    )
