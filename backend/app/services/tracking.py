"""Live food delivery tracking service with authenticated GPS and explicit Demo Mode.

Strictly distinguishes:
- LIVE_GPS: coordinates sent by an authenticated delivery partner / API key.
- DEMO_SIMULATION: deterministically generated courier coordinates along the route.

Never labels simulated coordinates as live GPS.
"""

from __future__ import annotations

import logging
import math
import queue
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.entities import DeliveryLocation, Order, OrderStatusEvent, Restaurant, User
from app.services.eta import (
    AVG_SPEED_KM_PER_MIN,
    ROAD_FACTOR,
    get_user_coordinates,
    haversine_km,
)
from app.services.simulator import ORDER_LIFECYCLE, STATUS_MESSAGES, sync_order_status

logger = logging.getLogger(__name__)

# 7 customer-facing delivery stages mapped deterministically on top of Order.status
DELIVERY_STAGES: List[Dict[str, str]] = [
    {"key": "ORDER_CONFIRMED", "label": "Order confirmed", "subtitle": "Your order is confirmed with the restaurant."},
    {"key": "PREPARING", "label": "Restaurant preparing", "subtitle": "Freshly cooking your dishes."},
    {"key": "READY_FOR_PICKUP", "label": "Ready for pickup", "subtitle": "Packed and sealed at the counter."},
    {"key": "PARTNER_ASSIGNED", "label": "Delivery partner assigned", "subtitle": "A partner is heading to pick up your order."},
    {"key": "PICKED_UP", "label": "Picked up", "subtitle": "Collected from the restaurant."},
    {"key": "ON_THE_WAY", "label": "On the way", "subtitle": "Heading toward your delivery address."},
    {"key": "DELIVERED", "label": "Delivered", "subtitle": "Enjoy your meal!"},
]

DEMO_PARTNER_ID = "DEMO-COURIER-01"
DEMO_PARTNER_NAME = "Demo Courier (Simulated)"
SOURCE_LIVE_GPS = "LIVE_GPS"
SOURCE_DEMO_SIMULATION = "DEMO_SIMULATION"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso_utc(dt: datetime) -> str:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return dt.isoformat() + "Z"


def validate_coordinates(lat: float, lng: float) -> Tuple[float, float]:
    """Ensure latitude/longitude are finite floats within geographic bounds."""
    if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)):
        raise ValueError("Latitude and longitude must be numeric.")
    f_lat = float(lat)
    f_lng = float(lng)
    if not (math.isfinite(f_lat) and math.isfinite(f_lng)):
        raise ValueError("Latitude and longitude must be finite numbers.")
    if not (-90.0 <= f_lat <= 90.0):
        raise ValueError("Latitude must be between -90 and 90 degrees.")
    if not (-180.0 <= f_lng <= 180.0):
        raise ValueError("Longitude must be between -180 and 180 degrees.")
    return f_lat, f_lng


def build_route_points(
    rest_lat: float,
    rest_lng: float,
    dest_lat: float,
    dest_lng: float,
    steps: int = 18,
) -> List[Dict[str, float]]:
    """Generate a deterministic, realistic slightly curved urban route polyline."""
    steps = max(4, int(steps))
    d_lat = dest_lat - rest_lat
    d_lng = dest_lng - rest_lng
    dist = math.hypot(d_lat, d_lng)

    # Perpendicular unit vector for subtle urban road curve
    if dist > 1e-6:
        perp_lat = -d_lng / dist
        perp_lng = d_lat / dist
    else:
        perp_lat = 0.0
        perp_lng = 0.0
    curve_amp = min(dist * 0.14, 0.0045)

    points: List[Dict[str, float]] = []
    for i in range(steps + 1):
        t = i / steps
        offset = math.sin(math.pi * t) * curve_amp
        points.append(
            {
                "lat": round(rest_lat + d_lat * t + perp_lat * offset, 6),
                "lng": round(rest_lng + d_lng * t + perp_lng * offset, 6),
            }
        )
    return points


def validate_timestamp(recorded_at: Optional[datetime]) -> datetime:
    """Validate optional GPS timestamp (reject >5m future or >24h stale timestamps)."""
    now = _utcnow()
    if recorded_at is None:
        return now
    ts = recorded_at.astimezone(timezone.utc).replace(tzinfo=None) if recorded_at.tzinfo else recorded_at
    delta_seconds = (ts - now).total_seconds()
    if delta_seconds > 300:
        raise ValueError("timestamp_invalid: GPS timestamp cannot be more than 5 minutes in the future.")
    if delta_seconds < -86400:
        raise ValueError("timestamp_invalid: GPS timestamp cannot be older than 24 hours.")
    return ts


def _order_coords(
    order: Order,
    restaurant: Restaurant,
    user: Optional[User],
) -> Tuple[Tuple[float, float], Tuple[float, float], bool]:
    rest_coords = (float(restaurant.lat), float(restaurant.lng))
    has_exact_user_coords = bool(user is not None and user.lat is not None and user.lng is not None)
    dest_coords = get_user_coordinates(
        user.lat if user else None,
        user.lng if user else None,
        order.city or (user.city if user else None),
        fallback_lat=restaurant.lat + 0.018,
        fallback_lng=restaurant.lng + 0.015,
    )
    is_estimated = not has_exact_user_coords
    # Guarantee visible separation on the map if user and restaurant share exact city-center coords
    if haversine_km(rest_coords[0], rest_coords[1], dest_coords[0], dest_coords[1]) < 0.25:
        dest_coords = (round(rest_coords[0] + 0.016, 6), round(rest_coords[1] + 0.018, 6))
        is_estimated = True
    return rest_coords, (float(dest_coords[0]), float(dest_coords[1])), is_estimated


def compute_progress(
    rest_coords: Tuple[float, float],
    dest_coords: Tuple[float, float],
    courier_coords: Optional[Tuple[float, float]],
    order_status: str,
) -> Tuple[float, float]:
    """Return (progress 0..1, remaining_road_distance_km)."""
    total_road_km = max(0.05, haversine_km(rest_coords[0], rest_coords[1], dest_coords[0], dest_coords[1]) * ROAD_FACTOR)
    if order_status == "DELIVERED":
        return 1.0, 0.0
    if courier_coords is None:
        return 0.0, round(total_road_km, 2)
    remaining_km = haversine_km(courier_coords[0], courier_coords[1], dest_coords[0], dest_coords[1]) * ROAD_FACTOR
    progress = max(0.0, min(1.0, 1.0 - (remaining_km / total_road_km)))
    return round(progress, 4), round(max(0.0, remaining_km), 2)


def map_tracking_stage(
    order_status: str,
    progress: float,
    has_partner: bool,
    has_location: bool,
    demo_step_hint: Optional[int] = None,
) -> Tuple[int, str, str]:
    """Map core 5-state Order.status + delivery telemetry to 7 customer-facing stages."""
    if order_status == "CANCELLED":
        return -1, "CANCELLED", "Cancelled"
    if order_status == "DELIVERED" or progress >= 0.995:
        idx = 6
    elif demo_step_hint is not None:
        if demo_step_hint <= 0:
            idx = 0
        elif demo_step_hint == 1:
            idx = 1
        elif demo_step_hint == 2:
            idx = 2
        elif demo_step_hint == 3:
            idx = 3
        elif demo_step_hint <= 5:
            idx = 4
        elif demo_step_hint < 12:
            idx = 5
        else:
            idx = 6
    elif order_status == "OUT_FOR_DELIVERY":
        idx = 5 if progress >= 0.15 else 4
    elif order_status == "PREPARING":
        if has_partner or (has_location and progress >= 0.06):
            idx = 3
        else:
            idx = 2
    elif order_status == "ACCEPTED":
        idx = 1
    else:
        idx = 0
    st = DELIVERY_STAGES[idx]
    return idx, st["key"], st["label"]


def compute_dynamic_eta(
    order: Order,
    remaining_distance_km: float,
    stage_index: int,
) -> int:
    if order.status in {"DELIVERED", "CANCELLED"} or stage_index == 6:
        return 0
    travel_min = math.ceil(remaining_distance_km / max(0.1, AVG_SPEED_KM_PER_MIN))
    if stage_index >= 5:
        return max(1, travel_min)
    prep_base = max(6, order.prep_minutes or 12)
    prep_factors = {0: 1.0, 1: 0.78, 2: 0.55, 3: 0.35, 4: 0.18}
    prep_rem = max(1, round(prep_base * prep_factors.get(stage_index, 0.35)))
    return max(1, prep_rem + travel_min)


def _set_order_status_at_least(db: Session, order: Order, target_status: str) -> bool:
    """Atomically advance an active order's status; returns False if cancelled/delivered."""
    if order.status in {"CANCELLED", "DELIVERED"} or target_status not in ORDER_LIFECYCLE:
        return False
    fresh_status = db.execute(
        select(Order.status).where(Order.id == order.id).with_for_update()
    ).scalar_one_or_none()
    if fresh_status is None or fresh_status in {"CANCELLED", "DELIVERED"}:
        if fresh_status is not None:
            order.status = fresh_status
        return False
    cur_idx = ORDER_LIFECYCLE.index(fresh_status) if fresh_status in ORDER_LIFECYCLE else 0
    tgt_idx = ORDER_LIFECYCLE.index(target_status)
    if tgt_idx <= cur_idx:
        return True
    now = _utcnow()
    res = db.execute(
        update(Order)
        .where(Order.id == order.id, Order.status == fresh_status)
        .values(status=target_status, status_step_override=tgt_idx, updated_at=now)
    )
    if res.rowcount != 1:
        db.refresh(order)
        return False
    for idx in range(cur_idx + 1, tgt_idx + 1):
        st = ORDER_LIFECYCLE[idx]
        db.add(
            OrderStatusEvent(
                order_id=order.id,
                status=st,
                message=STATUS_MESSAGES[st],
                created_at=now,
            )
        )
    order.status = target_status
    order.status_step_override = tgt_idx
    order.updated_at = now
    return True


class TrackingHub:
    """Thread-safe pub/sub broker for per-order SSE tracking updates."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: Dict[str, List[queue.Queue]] = {}

    def subscribe(self, order_id: str) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=100)
        with self._lock:
            self._subscribers.setdefault(order_id, []).append(q)
        return q

    def unsubscribe(self, order_id: str, q: queue.Queue) -> None:
        with self._lock:
            subs = self._subscribers.get(order_id, [])
            if q in subs:
                subs.remove(q)
            if not subs and order_id in self._subscribers:
                self._subscribers.pop(order_id, None)

    def publish(self, order_id: str, payload: Dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers.get(order_id, []))
        for q in subs:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except Exception:
                    pass


tracking_hub = TrackingHub()

# Active background demo simulation threads keyed by order_id
_demo_lock = threading.Lock()
_demo_stop_events: Dict[str, threading.Event] = {}


def is_demo_running(order_id: str) -> bool:
    with _demo_lock:
        ev = _demo_stop_events.get(order_id)
        return ev is not None and not ev.is_set()


def stop_demo_simulation(order_id: str) -> bool:
    with _demo_lock:
        ev = _demo_stop_events.pop(order_id, None)
    if ev is not None:
        ev.set()
        return True
    return False


def _serialize_location_event(
    loc: DeliveryLocation,
    order: Order,
    rest_coords: Tuple[float, float],
    dest_coords: Tuple[float, float],
    demo_step_hint: Optional[int] = None,
) -> Dict[str, Any]:
    progress, remaining_km = compute_progress(
        rest_coords, dest_coords, (loc.lat, loc.lng), order.status
    )
    has_partner = bool(order.delivery_partner_id or loc.partner_id)
    stage_idx, stage_key, stage_label = map_tracking_stage(
        order.status,
        progress,
        has_partner,
        True,
        demo_step_hint=demo_step_hint if loc.source == SOURCE_DEMO_SIMULATION else None,
    )
    eta_min = compute_dynamic_eta(order, remaining_km, stage_idx)
    return {
        "id": loc.id,
        "order_id": loc.order_id,
        "partner_id": loc.partner_id,
        "partner_name": order.delivery_partner_name or (
            DEMO_PARTNER_NAME if loc.source == SOURCE_DEMO_SIMULATION else f"Partner {loc.partner_id}"
        ),
        "lat": loc.lat,
        "lng": loc.lng,
        "source": loc.source,
        "recorded_at": _iso_utc(loc.recorded_at),
        "order_status": order.status,
        "tracking_stage": stage_key,
        "tracking_stage_index": stage_idx,
        "tracking_stage_label": stage_label,
        "progress": progress,
        "remaining_distance_km": remaining_km,
        "eta_minutes": eta_min,
        "demo_running": is_demo_running(order.id),
    }


def assign_delivery_partner(
    db: Session,
    order: Order,
    partner_id: str,
    partner_name: Optional[str] = None,
) -> Order:
    """Assign a delivery partner to a non-terminal order."""
    if order.status in {"CANCELLED", "DELIVERED"}:
        raise ValueError(f"Cannot assign delivery partner to order in status {order.status}.")
    clean_id = (partner_id or "").strip()[:64]
    if not clean_id:
        raise ValueError("Delivery partner ID is required.")
    order.delivery_partner_id = clean_id
    order.delivery_partner_name = (partner_name or f"Partner {clean_id}").strip()[:120]
    order.updated_at = _utcnow()
    db.commit()
    db.refresh(order)
    return order


def fetch_locations_since(db: Session, order: Order, after_id: int = 0) -> List[Dict[str, Any]]:
    restaurant = db.get(Restaurant, order.restaurant_id)
    user = db.get(User, order.user_id)
    if not restaurant:
        return []
    rest_coords, dest_coords, _ = _order_coords(order, restaurant, user)
    rows = db.scalars(
        select(DeliveryLocation)
        .where(DeliveryLocation.order_id == order.id, DeliveryLocation.id > after_id)
        .order_by(DeliveryLocation.id.asc())
        .limit(100)
    ).all()
    prior_demo_count = len(
        db.scalars(
            select(DeliveryLocation.id).where(
                DeliveryLocation.order_id == order.id,
                DeliveryLocation.source == SOURCE_DEMO_SIMULATION,
                DeliveryLocation.id <= after_id,
            )
        ).all()
    )
    results: List[Dict[str, Any]] = []
    demo_seen = prior_demo_count
    for loc in rows:
        hint = None
        if loc.source == SOURCE_DEMO_SIMULATION:
            hint = demo_seen
            demo_seen += 1
        results.append(_serialize_location_event(loc, order, rest_coords, dest_coords, demo_step_hint=hint))
    return results


def record_location_update(
    db: Session,
    order: Order,
    partner_id: str,
    lat: float,
    lng: float,
    source: str,
    partner_name: Optional[str] = None,
    recorded_at: Optional[datetime] = None,
    target_order_status: Optional[str] = None,
    enforce_assigned_partner: bool = False,
    demo_step_hint: Optional[int] = None,
) -> Dict[str, Any]:
    """Validate, persist, and broadcast a delivery location update."""
    if source not in {SOURCE_LIVE_GPS, SOURCE_DEMO_SIMULATION}:
        raise ValueError("Invalid location source.")
    fresh_status = db.execute(
        select(Order.status).where(Order.id == order.id).with_for_update()
    ).scalar_one_or_none()
    if fresh_status is not None:
        order.status = fresh_status
    if order.status in {"CANCELLED", "DELIVERED"}:
        raise ValueError(f"Cannot update location for order in status {order.status}.")

    v_lat, v_lng = validate_coordinates(lat, lng)
    ts = validate_timestamp(recorded_at)
    clean_partner = (partner_id or "").strip()[:64]
    if not clean_partner:
        raise ValueError("Delivery partner ID is required.")

    if enforce_assigned_partner:
        if order.delivery_partner_id and order.delivery_partner_id != DEMO_PARTNER_ID:
            if order.delivery_partner_id != clean_partner:
                raise PermissionError(
                    f"Order is assigned to partner '{order.delivery_partner_id}', not '{clean_partner}'."
                )

    restaurant = db.get(Restaurant, order.restaurant_id)
    user = db.get(User, order.user_id)
    if not restaurant:
        raise ValueError("Restaurant not found for order.")

    order.delivery_partner_id = clean_partner
    if partner_name:
        order.delivery_partner_name = partner_name.strip()[:120]
    elif source == SOURCE_DEMO_SIMULATION:
        order.delivery_partner_name = DEMO_PARTNER_NAME
    elif not order.delivery_partner_name:
        order.delivery_partner_name = f"Partner {clean_partner}"

    if target_order_status:
        advanced = _set_order_status_at_least(db, order, target_order_status)
        if not advanced and order.status == "CANCELLED":
            db.rollback()
            raise ValueError("Cannot update location for order in status CANCELLED.")

    loc = DeliveryLocation(
        order_id=order.id,
        partner_id=clean_partner,
        lat=v_lat,
        lng=v_lng,
        source=source,
        recorded_at=ts,
    )
    db.add(loc)
    order.updated_at = _utcnow()
    db.commit()
    db.refresh(loc)
    db.refresh(order)

    rest_coords, dest_coords, _ = _order_coords(order, restaurant, user)
    event_payload = _serialize_location_event(
        loc,
        order,
        rest_coords,
        dest_coords,
        demo_step_hint=demo_step_hint,
    )
    tracking_hub.publish(order.id, event_payload)
    return event_payload


def has_live_gps_courier(db: Session, order: Order) -> bool:
    """Return True if an order has a real (non-demo) assigned courier or LIVE_GPS telemetry."""
    if order.delivery_partner_id and order.delivery_partner_id != DEMO_PARTNER_ID:
        return True
    live_row = db.scalar(
        select(DeliveryLocation.id)
        .where(
            DeliveryLocation.order_id == order.id,
            DeliveryLocation.source == SOURCE_LIVE_GPS,
        )
        .limit(1)
    )
    return live_row is not None


def step_demo_courier(db: Session, order: Order) -> Dict[str, Any]:
    """Advance the explicitly labelled DEMO SIMULATION courier one step along the route."""
    if order.status == "CANCELLED":
        raise ValueError("Cannot simulate delivery for a cancelled order.")
    if order.status == "DELIVERED":
        stop_demo_simulation(order.id)
        raise ValueError("Order is already delivered. Simulation stopped.")
    if has_live_gps_courier(db, order):
        stop_demo_simulation(order.id)
        raise ValueError("Cannot run demo simulation on an order with a live GPS courier.")

    restaurant = db.get(Restaurant, order.restaurant_id)
    user = db.get(User, order.user_id)
    if not restaurant:
        raise ValueError("Restaurant not found for order.")

    rest_coords, dest_coords, _ = _order_coords(order, restaurant, user)
    route = build_route_points(rest_coords[0], rest_coords[1], dest_coords[0], dest_coords[1], steps=12)

    demo_count = len(
        db.scalars(
            select(DeliveryLocation.id).where(
                DeliveryLocation.order_id == order.id,
                DeliveryLocation.source == SOURCE_DEMO_SIMULATION,
            )
        ).all()
    )
    next_idx = min(len(route) - 1, demo_count)
    pt = route[next_idx]

    if next_idx >= len(route) - 1:
        target_status = "DELIVERED"
    elif next_idx >= 4:
        target_status = "OUT_FOR_DELIVERY"
    elif next_idx >= 2:
        target_status = "PREPARING"
    elif next_idx >= 1:
        target_status = "ACCEPTED"
    else:
        target_status = "PLACED"

    payload = record_location_update(
        db=db,
        order=order,
        partner_id=DEMO_PARTNER_ID,
        lat=pt["lat"],
        lng=pt["lng"],
        source=SOURCE_DEMO_SIMULATION,
        partner_name=DEMO_PARTNER_NAME,
        target_order_status=target_status,
        demo_step_hint=next_idx,
    )
    if payload["order_status"] == "DELIVERED":
        stop_demo_simulation(order.id)
        payload["demo_running"] = False
    return payload


def start_demo_simulation(order_id: str, step_seconds: float = 2.0) -> bool:
    """Start a background thread advancing the DEMO courier until delivered or stopped."""
    with _demo_lock:
        existing = _demo_stop_events.get(order_id)
        if existing is not None and not existing.is_set():
            return False
        stop_ev = threading.Event()
        _demo_stop_events[order_id] = stop_ev

    def _run() -> None:
        try:
            while not stop_ev.is_set():
                with SessionLocal() as db:
                    order = db.get(Order, order_id)
                    if not order or order.status in {"CANCELLED", "DELIVERED"}:
                        break
                    ev = step_demo_courier(db, order)
                    if ev["order_status"] == "DELIVERED":
                        break
                stop_ev.wait(timeout=max(0.5, step_seconds))
        except Exception as exc:
            logger.warning("Demo tracking loop stopped for %s: %s", order_id, exc)
        finally:
            with _demo_lock:
                if _demo_stop_events.get(order_id) is stop_ev:
                    _demo_stop_events.pop(order_id, None)

    t = threading.Thread(target=_run, name=f"demo-track-{order_id}", daemon=True)
    t.start()
    return True


def get_tracking_snapshot(db: Session, user: User, order_id: str) -> Dict[str, Any]:
    """Return full owner-only tracking snapshot including route, markers, timeline, and source label."""
    order = db.get(Order, order_id)
    if not order:
        raise LookupError("Order not found.")
    if order.user_id != user.id and user.role not in {"admin", "developer"}:
        raise PermissionError("Not authorized to view tracking for this order.")

    if not is_demo_running(order.id):
        has_demo_rows = (
            db.scalar(
                select(DeliveryLocation.id).where(
                    DeliveryLocation.order_id == order.id,
                    DeliveryLocation.source == SOURCE_DEMO_SIMULATION,
                ).limit(1)
            )
            is not None
        )
        # Do not let wall-clock simulator jump an order to DELIVERED while a user is driving DEMO waypoints
        if not has_demo_rows:
            sync_order_status(order, db)
    restaurant = db.get(Restaurant, order.restaurant_id)
    if not restaurant:
        raise LookupError("Restaurant not found for order.")
    owner = db.get(User, order.user_id)

    rest_coords, dest_coords, destination_is_estimated = _order_coords(order, restaurant, owner)
    route = build_route_points(rest_coords[0], rest_coords[1], dest_coords[0], dest_coords[1], steps=18)

    locs = db.scalars(
        select(DeliveryLocation)
        .where(DeliveryLocation.order_id == order.id)
        .order_by(DeliveryLocation.id.desc())
        .limit(50)
    ).all()
    latest = locs[0] if locs else None
    courier_coords = (latest.lat, latest.lng) if latest else None

    demo_count = sum(1 for row in locs if row.source == SOURCE_DEMO_SIMULATION)
    if latest and latest.source == SOURCE_DEMO_SIMULATION and len(locs) >= 50:
        demo_count = len(
            db.scalars(
                select(DeliveryLocation.id).where(
                    DeliveryLocation.order_id == order.id,
                    DeliveryLocation.source == SOURCE_DEMO_SIMULATION,
                )
            ).all()
        )
    demo_step_hint = (demo_count - 1) if (latest and latest.source == SOURCE_DEMO_SIMULATION and demo_count > 0) else None

    progress, remaining_km = compute_progress(rest_coords, dest_coords, courier_coords, order.status)
    has_partner = bool(order.delivery_partner_id or latest)
    stage_idx, stage_key, stage_label = map_tracking_stage(
        order.status,
        progress,
        has_partner,
        latest is not None,
        demo_step_hint=demo_step_hint,
    )
    eta_min = compute_dynamic_eta(order, remaining_km, stage_idx)

    source_mode = latest.source if latest else "AWAITING_LOCATION"
    is_simulated = source_mode == SOURCE_DEMO_SIMULATION

    # If a demo order is already DELIVERED, ensure the simulated marker sits at the destination pin
    courier_payload = (
        {
            "id": latest.id,
            "partner_id": latest.partner_id,
            "lat": dest_coords[0] if (is_simulated and order.status == "DELIVERED") else latest.lat,
            "lng": dest_coords[1] if (is_simulated and order.status == "DELIVERED") else latest.lng,
            "source": latest.source,
            "recorded_at": _iso_utc(latest.recorded_at),
        }
        if latest
        else None
    )

    return {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": restaurant.name,
        "restaurant_cuisine": restaurant.cuisine,
        "restaurant_location": {"lat": rest_coords[0], "lng": rest_coords[1]},
        "customer_location": {"lat": dest_coords[0], "lng": dest_coords[1]},
        "destination_is_estimated": destination_is_estimated,
        "delivery_address": order.delivery_address,
        "city": order.city,
        "courier_location": courier_payload,
        "partner_id": order.delivery_partner_id,
        "partner_name": order.delivery_partner_name,
        "source_mode": source_mode,
        "is_simulated": is_simulated,
        "demo_running": is_demo_running(order.id),
        "demo_step_count": demo_count,
        "route": route,
        "progress": progress,
        "total_distance_km": round(
            haversine_km(rest_coords[0], rest_coords[1], dest_coords[0], dest_coords[1]) * ROAD_FACTOR, 2
        ),
        "remaining_distance_km": remaining_km,
        "eta_minutes": eta_min,
        "order_status": order.status,
        "tracking_stage": stage_key,
        "tracking_stage_index": stage_idx,
        "tracking_stage_label": stage_label,
        "stages": DELIVERY_STAGES,
        "can_cancel": order.status in {"PLACED", "ACCEPTED", "PREPARING"},
        "subtotal": order.subtotal,
        "tax": order.tax,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
            }
            for item in order.items
        ],
        "events": [
            {"status": ev.status, "message": ev.message, "created_at": _iso_utc(ev.created_at)}
            for ev in order.events
        ],
        "latest_event_id": latest.id if latest else 0,
        "created_at": _iso_utc(order.created_at),
        "updated_at": _iso_utc(order.updated_at),
    }
