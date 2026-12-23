"""Deterministic order lifecycle simulator.

Lifecycle:
    PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    (or CANCELLED before OUT_FOR_DELIVERY / DELIVERED)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.entities import Order, OrderStatusEvent

ORDER_LIFECYCLE: List[str] = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]

STATUS_MESSAGES = {
    "PLACED": "Order placed and waiting for restaurant confirmation.",
    "ACCEPTED": "Restaurant accepted your order.",
    "PREPARING": "Chef is freshly preparing your dishes.",
    "OUT_FOR_DELIVERY": "Delivery partner picked up your order and is on the way.",
    "DELIVERED": "Order delivered. Enjoy your meal!",
    "CANCELLED": "Order was cancelled.",
}

CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED", "PREPARING"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def sync_order_status(order: Order, db: Session, advance_steps: int = 0) -> Order:
    """Update order status deterministically based on elapsed time or explicit step advance."""
    if order.status == "CANCELLED" or order.status == "DELIVERED":
        return order

    settings = get_settings()
    step_seconds = max(1, settings.order_simulator_step_seconds)

    elapsed = max(0.0, (_utcnow() - order.created_at).total_seconds())
    time_idx = min(len(ORDER_LIFECYCLE) - 1, int(elapsed // step_seconds))

    current_idx = ORDER_LIFECYCLE.index(order.status) if order.status in ORDER_LIFECYCLE else 0
    override_idx = order.status_step_override if order.status_step_override is not None else current_idx
    if advance_steps > 0:
        override_idx = min(len(ORDER_LIFECYCLE) - 1, max(current_idx, override_idx) + advance_steps)
        order.status_step_override = override_idx

    target_idx = max(current_idx, time_idx, override_idx)
    if target_idx > current_idx:
        for idx in range(current_idx + 1, target_idx + 1):
            st = ORDER_LIFECYCLE[idx]
            db.add(
                OrderStatusEvent(
                    order_id=order.id,
                    status=st,
                    message=STATUS_MESSAGES[st],
                    created_at=_utcnow(),
                )
            )
        order.status = ORDER_LIFECYCLE[target_idx]
        order.updated_at = _utcnow()
        db.commit()
        db.refresh(order)

    return order


def remaining_eta_minutes(order: Order) -> int:
    if order.status in {"DELIVERED", "CANCELLED"}:
        return 0
    idx = ORDER_LIFECYCLE.index(order.status) if order.status in ORDER_LIFECYCLE else 0
    fractions = {0: 1.0, 1: 0.85, 2: 0.6, 3: 0.3, 4: 0.0}
    return max(1, round(order.eta_minutes * fractions.get(idx, 1.0)))
