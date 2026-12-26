"""Authenticated Order Tracking, GPS update, Demo Simulation, and SSE router."""

from __future__ import annotations

import hmac
import json
import queue
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token, get_current_user, is_token_revoked, resolve_user_from_token
from app.config import get_settings
from app.database import SessionLocal, get_db
from app.models.entities import Order, User
from app.services import tracking

router = APIRouter(prefix="/api/orders", tags=["tracking"])
_optional_bearer = HTTPBearer(auto_error=False)

ALLOWED_GPS_ROLES = {"courier", "driver", "admin", "developer"}


class LocationUpdateIn(BaseModel):
    delivery_partner_id: str = Field(..., min_length=1, max_length=64)
    delivery_partner_name: Optional[str] = Field(default=None, max_length=120)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    timestamp: Optional[datetime] = None


class AssignPartnerIn(BaseModel):
    delivery_partner_id: str = Field(..., min_length=1, max_length=64)
    delivery_partner_name: Optional[str] = Field(default=None, max_length=120)


class DemoControlIn(BaseModel):
    action: str = Field(..., pattern="^(start|step|stop)$")
    step_seconds: float = Field(default=2.0, ge=0.5, le=10.0)


@router.post("/{order_id}/assign-partner")
def assign_partner(
    order_id: str,
    payload: AssignPartnerIn,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
    x_delivery_api_key: Optional[str] = Header(default=None, alias="X-Delivery-Api-Key"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Assign a delivery partner to an order (admin/developer or X-Delivery-Api-Key only)."""
    settings = get_settings()
    authorized_by_key = bool(
        x_delivery_api_key
        and settings.delivery_partner_api_key
        and hmac.compare_digest(x_delivery_api_key.strip(), settings.delivery_partner_api_key.strip())
    )
    if not authorized_by_key:
        if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to assign delivery partners.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        caller = resolve_user_from_token(credentials.credentials, db)
        if caller.role not in {"admin", "developer"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only admins, developers, or dispatch API keys can assign delivery partners.",
            )

    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    try:
        updated = tracking.assign_delivery_partner(
            db=db,
            order=order,
            partner_id=payload.delivery_partner_id,
            partner_name=payload.delivery_partner_name,
        )
        return {
            "ok": True,
            "order_id": updated.id,
            "delivery_partner_id": updated.delivery_partner_id,
            "delivery_partner_name": updated.delivery_partner_name,
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("/{order_id}/tracking")
def get_order_tracking(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return tracking.get_tracking_snapshot(db, current_user, order_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))


@router.post("/{order_id}/location")
def post_delivery_location(
    order_id: str,
    payload: LocationUpdateIn,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
    x_delivery_api_key: Optional[str] = Header(default=None, alias="X-Delivery-Api-Key"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Authenticated live GPS update endpoint for delivery partners only.

    Accepts either:
    - X-Delivery-Api-Key matching DELIVERY_PARTNER_API_KEY env var, OR
    - Bearer JWT for a user with role in {courier, driver, admin, developer}.
    Strictly rejects unauthenticated requests (401) and normal customers (403).
    Always persists source='LIVE_GPS'.
    """
    settings = get_settings()
    authorized_by_key = False
    if x_delivery_api_key and settings.delivery_partner_api_key:
        authorized_by_key = hmac.compare_digest(
            x_delivery_api_key.strip(),
            settings.delivery_partner_api_key.strip(),
        )

    caller: Optional[User] = None
    if not authorized_by_key:
        if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required for delivery GPS updates.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        caller = resolve_user_from_token(credentials.credentials, db)
        if caller.role not in ALLOWED_GPS_ROLES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authenticated delivery partners or admins can submit live GPS updates.",
            )

    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    # Strict delivery partner identity + assignment enforcement for courier/driver JWT callers
    if caller is not None and caller.role in {"courier", "driver"}:
        if payload.delivery_partner_id.strip() != caller.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Authenticated delivery partner cannot impersonate a different partner ID.",
            )
        if not order.delivery_partner_id or order.delivery_partner_id != caller.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the assigned delivery partner can update GPS coordinates for this order.",
            )

    try:
        event = tracking.record_location_update(
            db=db,
            order=order,
            partner_id=payload.delivery_partner_id,
            lat=payload.latitude,
            lng=payload.longitude,
            source=tracking.SOURCE_LIVE_GPS,
            partner_name=payload.delivery_partner_name,
            recorded_at=payload.timestamp,
            enforce_assigned_partner=True,
        )
        return {"ok": True, "location": event}
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        msg = str(exc)
        if msg.startswith("timestamp_invalid:"):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=msg.replace("timestamp_invalid:", "").strip())
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)


@router.post("/{order_id}/tracking/demo")
def control_demo_tracking(
    order_id: str,
    payload: DemoControlIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Owner-only explicitly labelled DEMO SIMULATION delivery controls."""
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if order.user_id != current_user.id and current_user.role not in {"admin", "developer"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to control tracking for this order.")

    try:
        if payload.action == "stop":
            stopped = tracking.stop_demo_simulation(order.id)
            return {
                "ok": True,
                "action": "stop",
                "stopped": stopped,
                "source": tracking.SOURCE_DEMO_SIMULATION,
                "snapshot": tracking.get_tracking_snapshot(db, current_user, order.id),
            }

        if payload.action == "step":
            if tracking.has_live_gps_courier(db, order):
                raise ValueError("Cannot run demo simulation on an order with a live GPS courier.")
            event = tracking.step_demo_courier(db, order)
            return {
                "ok": True,
                "action": "step",
                "source": tracking.SOURCE_DEMO_SIMULATION,
                "location": event,
                "snapshot": tracking.get_tracking_snapshot(db, current_user, order.id),
            }

        # action == "start"
        if order.status in {"CANCELLED", "DELIVERED"}:
            raise ValueError(f"Cannot start demo delivery for order in status {order.status}.")
        if tracking.has_live_gps_courier(db, order):
            raise ValueError("Cannot start demo simulation on an order with a live GPS courier.")
        started = tracking.start_demo_simulation(order.id, step_seconds=payload.step_seconds)
        return {
            "ok": True,
            "action": "start",
            "started": started,
            "source": tracking.SOURCE_DEMO_SIMULATION,
            "snapshot": tracking.get_tracking_snapshot(db, current_user, order.id),
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


def _is_stream_token_valid(jti: Optional[str], exp: Optional[int]) -> bool:
    """Return False once the stream's JWT has expired or been revoked via logout."""
    if exp is not None and datetime.now(timezone.utc).timestamp() >= float(exp):
        return False
    if jti:
        with SessionLocal() as auth_db:
            if is_token_revoked(jti, auth_db):
                return False
    return True


@router.get("/{order_id}/tracking/stream")
def stream_order_tracking(
    order_id: str,
    after_id: int = Query(default=0, ge=0),
    last_event_id: Optional[str] = Header(default=None, alias="Last-Event-ID"),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Owner-only SSE stream delivering live GPS or demo-simulated location events."""
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if order.user_id != current_user.id and current_user.role not in {"admin", "developer"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to stream tracking for this order.")

    token_jti: Optional[str] = None
    token_exp: Optional[int] = None
    if isinstance(credentials, HTTPAuthorizationCredentials) and credentials.credentials:
        tok_payload = decode_access_token(credentials.credentials)
        token_jti = str(tok_payload["jti"]) if tok_payload.get("jti") else None
        token_exp = int(tok_payload["exp"]) if tok_payload.get("exp") is not None else None

    cursor = after_id
    if last_event_id and last_event_id.isdigit():
        cursor = max(cursor, int(last_event_id))

    def _event_gen():
        nonlocal cursor
        # Flush immediately so EventSource / fetch SSE transitions to connected right away
        yield ": connected\n\n"

        # Subscribe BEFORE replay to avoid missing an update between replay and subscribe
        sub_q = tracking.tracking_hub.subscribe(order_id)
        try:
            # Replay missed persisted events strictly after cursor using a short-lived session
            with SessionLocal() as replay_db:
                replay_order = replay_db.get(Order, order_id)
                replay = (
                    tracking.fetch_locations_since(replay_db, replay_order, after_id=cursor)
                    if replay_order
                    else []
                )
            for item in replay:
                if not _is_stream_token_valid(token_jti, token_exp):
                    yield 'event: auth_closed\ndata: {"reason":"token_expired_or_revoked"}\n\n'
                    return
                ev_id = int(item["id"])
                if ev_id > cursor:
                    cursor = ev_id
                    yield f"id: {ev_id}\nevent: location\ndata: {json.dumps(item)}\n\n"

            while True:
                if not _is_stream_token_valid(token_jti, token_exp):
                    yield 'event: auth_closed\ndata: {"reason":"token_expired_or_revoked"}\n\n'
                    return
                try:
                    item = sub_q.get(timeout=15.0)
                    if not _is_stream_token_valid(token_jti, token_exp):
                        yield 'event: auth_closed\ndata: {"reason":"token_expired_or_revoked"}\n\n'
                        return
                    ev_id = int(item.get("id", 0))
                    if ev_id > cursor:
                        cursor = ev_id
                        yield f"id: {ev_id}\nevent: location\ndata: {json.dumps(item)}\n\n"
                except queue.Empty:
                    if not _is_stream_token_valid(token_jti, token_exp):
                        yield 'event: auth_closed\ndata: {"reason":"token_expired_or_revoked"}\n\n'
                        return
                    yield ": keep-alive\n\n"
        finally:
            tracking.tracking_hub.unsubscribe(order_id, sub_q)

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
