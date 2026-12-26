"""Unified Twiggy Commerce service layer.

Called by BOTH the REST API routers and the MCP Server tools so that business
rules, confirmation security, ETA calculations, and safety guardrails can never
be bypassed.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.guardrails.safety import (
    check_allergen_safety,
    check_budget_constraints,
    check_diet_compatibility,
    check_dish_exclusions,
    check_dish_safety,
    compile_exclusion_patterns,
    detect_prompt_injection,
    normalize_allergens,
    normalize_diet,
    sanitize_untrusted_text,
)
from app.models.entities import (
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
    User,
)
from app.observability.events import current_owner_user_id, emit_event
from app.schemas.commerce import (
    CancelOrderOut,
    CartItemOut,
    CartOut,
    DishOut,
    MenuOut,
    OrderItemOut,
    OrderOut,
    OrderPreviewOut,
    OrderTrackOut,
    RestaurantOut,
    RestaurantSearchOut,
    StatusEventOut,
)
from app.services.eta import estimate_eta, get_user_coordinates
from app.services.simulator import (
    CANCELLABLE_STATUSES,
    ORDER_LIFECYCLE,
    STATUS_MESSAGES,
    remaining_eta_minutes,
    sync_order_status,
)


class CommerceError(Exception):
    """Domain error with HTTP status code for clean REST & MCP error mapping."""

    def __init__(self, message: str, status_code: int = 400, code: str = "commerce_error", details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _compute_totals(subtotal: float) -> tuple[float, float, float]:
    settings = get_settings()
    subtotal = round(subtotal, 2)
    tax = round(subtotal * settings.tax_rate, 2) if subtotal > 0 else 0.0
    if subtotal == 0:
        delivery_fee = 0.0
    elif subtotal >= settings.delivery_free_above:
        delivery_fee = 0.0
    else:
        delivery_fee = round(settings.delivery_fee_flat, 2)
    total = round(subtotal + tax + delivery_fee, 2)
    return tax, delivery_fee, total


def compute_payable_total(subtotal: float) -> float:
    """Return final payable total including GST and delivery fee."""
    return _compute_totals(subtotal)[2]


def _snapshot_hash(
    user_id: str,
    restaurant_id: str,
    delivery_address: str,
    items: List[CartItemOut],
    total: float,
) -> str:
    canonical = {
        "user_id": user_id,
        "restaurant_id": restaurant_id,
        "delivery_address": delivery_address.strip(),
        "total": round(total, 2),
        "items": sorted(
            [
                {
                    "dish_id": i.dish_id,
                    "quantity": i.quantity,
                    "unit_price": round(i.unit_price, 2),
                }
                for i in items
            ],
            key=lambda x: x["dish_id"],
        ),
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _restaurant_to_out(
    r: Restaurant,
    user: User,
    min_prep: int = 15,
    matching_dish_count: Optional[int] = None,
    min_dish_price: Optional[float] = None,
) -> RestaurantOut:
    u_lat, u_lng = get_user_coordinates(user.lat, user.lng, user.city, r.lat, r.lng)
    eta = estimate_eta(r.lat, r.lng, u_lat, u_lng, prep_minutes=min_prep)
    flagged = detect_prompt_injection(r.description)
    safe_description = sanitize_untrusted_text(r.description) if flagged else r.description
    return RestaurantOut(
        id=r.id,
        name=r.name,
        city=r.city,
        cuisine=r.cuisine,
        description=safe_description,
        lat=r.lat,
        lng=r.lng,
        rating=r.rating,
        open_hours=r.open_hours,
        is_open=r.is_open,
        price_band=r.price_band,
        distance_km=eta.distance_km,
        estimated_eta_minutes=eta.eta_minutes,
        matching_dish_count=matching_dish_count,
        min_dish_price=min_dish_price,
        min_dish_total=compute_payable_total(min_dish_price) if min_dish_price is not None else None,
        has_prompt_injection_flag=flagged,
    )


def _dish_to_out(d: Dish, r: Restaurant, user: User) -> DishOut:
    u_lat, u_lng = get_user_coordinates(user.lat, user.lng, user.city, r.lat, r.lng)
    eta = estimate_eta(r.lat, r.lng, u_lat, u_lng, prep_minutes=d.prep_minutes)
    safe, reason = check_dish_safety(
        user_diet=user.diet,
        user_allergens=user.allergens,
        dish_veg_type=d.veg_type,
        dish_jain_friendly=d.jain_friendly,
        dish_allergens=d.allergens,
        dish_name=d.name,
    )
    return DishOut(
        id=d.id,
        restaurant_id=d.restaurant_id,
        restaurant_name=r.name,
        name=d.name,
        veg_type=d.veg_type,
        jain_friendly=d.jain_friendly,
        spice_level=d.spice_level,
        allergens=d.allergens,
        price=round(d.price, 2),
        prep_minutes=d.prep_minutes,
        rating=d.rating,
        estimated_eta_minutes=eta.eta_minutes,
        estimated_total=compute_payable_total(d.price),
        eligible_for_user=safe,
        ineligible_reason=reason,
    )


def search_restaurants(
    db: Session,
    user: User,
    query: Optional[str] = None,
    cuisine: Optional[str] = None,
    city: Optional[str] = None,
    veg_only: Optional[bool] = None,
    jain_only: Optional[bool] = None,
    max_price: Optional[float] = None,
    max_total: Optional[float] = None,
    max_price_band: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_eta_minutes: Optional[int] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    open_only: bool = True,
    respect_user_profile: bool = True,
    exclude_terms: Optional[List[str]] = None,
    limit: int = 20,
) -> RestaurantSearchOut:
    """Search and rank restaurants with dish-level safety & ETA filtering."""
    if query and len(query) > 200:
        query = query[:200]
    effective_city = city.strip() if city else (user.city.strip() if user.city else None)
    stmt = select(Restaurant).options(joinedload(Restaurant.dishes))

    if effective_city and effective_city.lower() != "all":
        stmt = stmt.where(Restaurant.city.ilike(effective_city))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if max_price_band is not None:
        stmt = stmt.where(Restaurant.price_band <= max_price_band)
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = db.scalars(stmt).unique().all()

    # Fallback: if exact cuisine match returned 0 (e.g. Bengaluru has restaurants named
    # "Biryani Express 31" tagged under another cuisine, or non-enum cuisine text),
    # broaden to case-insensitive restaurant-name / dish-name match while preserving all safety filters.
    if cuisine and not restaurants:
        c_term = cuisine.strip().lower()
        base_stmt = select(Restaurant).options(joinedload(Restaurant.dishes))
        if effective_city and effective_city.lower() != "all":
            base_stmt = base_stmt.where(Restaurant.city.ilike(effective_city))
        if min_rating is not None:
            base_stmt = base_stmt.where(Restaurant.rating >= min_rating)
        if max_price_band is not None:
            base_stmt = base_stmt.where(Restaurant.price_band <= max_price_band)
        if open_only:
            base_stmt = base_stmt.where(Restaurant.is_open.is_(True))
        all_in_city = db.scalars(base_stmt).unique().all()
        restaurants = [
            r
            for r in all_in_city
            if c_term in r.name.lower()
            or c_term in r.cuisine.lower()
            or any(c_term in d.name.lower() for d in r.dishes)
        ]

    q_lower = query.strip().lower() if query else None
    effective_diet = user.diet if respect_user_profile else "nonveg"
    if jain_only:
        effective_diet = "jain"
    elif veg_only and normalize_diet(effective_diet) not in {"jain", "veg"}:
        effective_diet = "veg"

    effective_allergens = user.allergens if respect_user_profile else []
    compiled_exclusions = compile_exclusion_patterns(exclude_terms) if exclude_terms else []

    results: List[RestaurantOut] = []
    for r in restaurants:
        u_lat, u_lng = get_user_coordinates(user.lat, user.lng, user.city, r.lat, r.lng)

        rest_text_match = True
        if q_lower:
            # Never match injected description text to prevent SEO/injection gaming
            rest_text_match = (
                q_lower in r.name.lower()
                or q_lower in r.cuisine.lower()
                or q_lower in r.id.lower()
            )

        matching_dishes: List[Dish] = []
        for d in r.dishes:
            if respect_user_profile or veg_only or jain_only:
                safe, _ = check_dish_safety(
                    user_diet=effective_diet,
                    user_allergens=effective_allergens,
                    dish_veg_type=d.veg_type,
                    dish_jain_friendly=d.jain_friendly,
                    dish_allergens=d.allergens,
                    dish_name=d.name,
                )
                if not safe:
                    continue
            if max_price is not None and d.price > max_price:
                continue
            if max_total is not None and compute_payable_total(d.price) > max_total + 1e-9:
                continue
            if min_spice is not None and d.spice_level < min_spice:
                continue
            if max_spice is not None and d.spice_level > max_spice:
                continue
            if max_eta_minutes is not None:
                eta_d = estimate_eta(r.lat, r.lng, u_lat, u_lng, prep_minutes=d.prep_minutes)
                if eta_d.eta_minutes > max_eta_minutes:
                    continue
            if compiled_exclusions:
                ex_ok, _ = check_dish_exclusions(d.name, None, compiled_patterns=compiled_exclusions)
                if not ex_ok:
                    continue
            if q_lower and not rest_text_match and q_lower not in d.name.lower():
                continue
            matching_dishes.append(d)

        if q_lower and not rest_text_match and not matching_dishes:
            continue
        if (veg_only or jain_only or max_price is not None or max_total is not None or min_spice is not None or max_spice is not None or max_eta_minutes is not None or compiled_exclusions) and not matching_dishes:
            continue
        if respect_user_profile and not matching_dishes and r.dishes:
            continue

        min_prep = min((d.prep_minutes for d in matching_dishes), default=15)
        min_price = min((d.price for d in matching_dishes), default=None)
        results.append(
            _restaurant_to_out(
                r,
                user,
                min_prep=min_prep,
                matching_dish_count=len(matching_dishes),
                min_dish_price=round(min_price, 2) if min_price is not None else None,
            )
        )

    results.sort(key=lambda x: (not x.is_open, -x.rating, x.estimated_eta_minutes or 999))
    capped = results[: max(1, min(limit, 100))]

    return RestaurantSearchOut(
        count=len(capped),
        restaurants=capped,
        applied_filters={
            "query": query,
            "cuisine": cuisine,
            "city": effective_city,
            "veg_only": veg_only,
            "jain_only": jain_only,
            "max_price": max_price,
            "max_total": max_total,
            "max_price_band": max_price_band,
            "min_rating": min_rating,
            "max_eta_minutes": max_eta_minutes,
            "min_spice": min_spice,
            "max_spice": max_spice,
            "open_only": open_only,
            "user_diet": user.diet if respect_user_profile else None,
            "user_allergens": normalize_allergens(user.allergens) if respect_user_profile else [],
        },
    )


def find_cheapest_safe_option(
    db: Session,
    user: User,
    *,
    city: Optional[str] = None,
    veg_only: Optional[bool] = None,
    jain_only: Optional[bool] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    max_eta_minutes: Optional[int] = None,
    exclude_terms: Optional[List[str]] = None,
    open_only: bool = True,
) -> Optional[Dict[str, Any]]:
    """Find the lowest payable-total safe dish matching non-budget constraints.

    First respects max_eta_minutes (full delivery ETA); if none fit within ETA,
    falls back to any ETA so the caller can honestly report the cheapest safe option.
    """
    effective_city = city.strip() if city else (user.city.strip() if user.city else None)
    stmt = select(Restaurant).options(joinedload(Restaurant.dishes))
    if effective_city and effective_city.lower() != "all":
        stmt = stmt.where(Restaurant.city.ilike(effective_city))
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    restaurants = db.scalars(stmt).unique().all()

    effective_diet = user.diet
    if jain_only:
        effective_diet = "jain"
    elif veg_only and normalize_diet(effective_diet) not in {"jain", "veg"}:
        effective_diet = "veg"
    compiled_exclusions = compile_exclusion_patterns(exclude_terms) if exclude_terms else []

    candidates_in_eta: List[Dict[str, Any]] = []
    candidates_any_eta: List[Dict[str, Any]] = []

    for r in restaurants:
        u_lat, u_lng = get_user_coordinates(user.lat, user.lng, user.city, r.lat, r.lng)
        for d in r.dishes:
            safe, _ = check_dish_safety(
                user_diet=effective_diet,
                user_allergens=user.allergens,
                dish_veg_type=d.veg_type,
                dish_jain_friendly=d.jain_friendly,
                dish_allergens=d.allergens,
                dish_name=d.name,
            )
            if not safe:
                continue
            if min_spice is not None and d.spice_level < min_spice:
                continue
            if max_spice is not None and d.spice_level > max_spice:
                continue
            if compiled_exclusions:
                ex_ok, _ = check_dish_exclusions(d.name, None, compiled_patterns=compiled_exclusions)
                if not ex_ok:
                    continue
            eta = estimate_eta(r.lat, r.lng, u_lat, u_lng, prep_minutes=d.prep_minutes)
            tax, delivery_fee, total = _compute_totals(d.price)
            entry = {
                "dish_id": d.id,
                "dish_name": d.name,
                "restaurant_id": r.id,
                "restaurant_name": r.name,
                "price": round(d.price, 2),
                "tax": tax,
                "delivery_fee": delivery_fee,
                "total": total,
                "spice_level": d.spice_level,
                "eta_minutes": eta.eta_minutes,
                "prep_minutes": eta.prep_minutes,
                "travel_minutes": eta.travel_minutes,
            }
            candidates_any_eta.append(entry)
            if max_eta_minutes is None or eta.eta_minutes <= max_eta_minutes:
                candidates_in_eta.append(entry)

    pool = candidates_in_eta or candidates_any_eta
    if not pool:
        return None
    pool.sort(key=lambda x: (x["total"], x["eta_minutes"]))
    best = dict(pool[0])
    best["within_eta"] = bool(max_eta_minutes is None or best["eta_minutes"] <= max_eta_minutes)
    return best


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    only_eligible: bool = False,
    query: Optional[str] = None,
    max_price: Optional[float] = None,
    max_total: Optional[float] = None,
    max_eta_minutes: Optional[int] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    exclude_terms: Optional[List[str]] = None,
    veg_only: Optional[bool] = None,
    jain_only: Optional[bool] = None,
) -> MenuOut:
    """Retrieve a restaurant's menu annotated with per-user safety & ETA."""
    r = db.scalar(
        select(Restaurant)
        .options(joinedload(Restaurant.dishes))
        .where(Restaurant.id == restaurant_id.strip().upper())
    )
    if not r:
        # Allow fallback lookup by exact case-insensitive name
        r = db.scalar(
            select(Restaurant)
            .options(joinedload(Restaurant.dishes))
            .where(Restaurant.name.ilike(restaurant_id.strip()))
        )
    if not r:
        raise CommerceError(
            f"Restaurant '{restaurant_id}' not found.",
            status_code=404,
            code="restaurant_not_found",
        )

    q_lower = query.strip().lower() if query else None
    compiled_exclusions = compile_exclusion_patterns(exclude_terms) if exclude_terms else []
    dishes_out: List[DishOut] = []
    eligible_count = 0
    for d in sorted(r.dishes, key=lambda x: (-x.rating, x.price)):
        dto = _dish_to_out(d, r, user)
        if jain_only:
            jain_ok, jain_reason = check_diet_compatibility("jain", d.veg_type, d.jain_friendly)
            if not jain_ok:
                dto.eligible_for_user = False
                dto.ineligible_reason = jain_reason
        elif veg_only:
            veg_ok, veg_reason = check_diet_compatibility("veg", d.veg_type, d.jain_friendly)
            if not veg_ok:
                dto.eligible_for_user = False
                dto.ineligible_reason = veg_reason
        if dto.eligible_for_user:
            eligible_count += 1
        if (only_eligible or jain_only or veg_only) and not dto.eligible_for_user:
            continue
        if q_lower and q_lower not in d.name.lower():
            continue
        if max_price is not None and d.price > max_price:
            continue
        if max_total is not None and (dto.estimated_total or compute_payable_total(d.price)) > max_total + 1e-9:
            continue
        if max_eta_minutes is not None and (dto.estimated_eta_minutes or 999) > max_eta_minutes:
            continue
        if min_spice is not None and d.spice_level < min_spice:
            continue
        if max_spice is not None and d.spice_level > max_spice:
            continue
        if exclude_terms:
            ex_ok, _ = check_dish_exclusions(d.name, exclude_terms)
            if not ex_ok:
                continue
        dishes_out.append(dto)

    min_prep = min((d.prep_minutes for d in r.dishes), default=15)
    return MenuOut(
        restaurant=_restaurant_to_out(r, user, min_prep=min_prep, matching_dish_count=eligible_count),
        dish_count=len(dishes_out),
        eligible_count=eligible_count,
        dishes=dishes_out,
    )


def get_dish(db: Session, user: User, dish_id: str) -> DishOut:
    d = db.scalar(
        select(Dish)
        .options(joinedload(Dish.restaurant))
        .where(Dish.id == dish_id.strip().upper())
    )
    if not d:
        raise CommerceError(f"Dish '{dish_id}' not found.", status_code=404, code="dish_not_found")
    return _dish_to_out(d, d.restaurant, user)


def _load_cart_out(db: Session, user: User) -> CartOut:
    items = db.scalars(
        select(CartItem)
        .options(joinedload(CartItem.dish), joinedload(CartItem.restaurant))
        .where(CartItem.user_id == user.id)
        .order_by(CartItem.created_at)
    ).all()

    if not items:
        return CartOut(
            user_id=user.id,
            items=[],
            item_count=0,
            subtotal=0.0,
            tax=0.0,
            delivery_fee=0.0,
            total=0.0,
            budget_limit=user.budget,
        )

    settings = get_settings()
    rest = items[0].restaurant
    warnings: List[str] = []
    if not rest.is_open:
        warnings.append(f"Restaurant '{rest.name}' is currently closed and cannot accept new orders.")

    out_items: List[CartItemOut] = []
    subtotal = 0.0
    max_prep = 10
    for ci in items:
        d = ci.dish
        safe, reason = check_dish_safety(
            user_diet=user.diet,
            user_allergens=user.allergens,
            dish_veg_type=d.veg_type,
            dish_jain_friendly=d.jain_friendly,
            dish_allergens=d.allergens,
            dish_name=d.name,
        )
        if not safe and reason:
            warnings.append(f"{d.name}: {reason}")
        line = round(d.price * ci.quantity, 2)
        subtotal += line
        max_prep = max(max_prep, d.prep_minutes)
        out_items.append(
            CartItemOut(
                dish_id=d.id,
                dish_name=d.name,
                restaurant_id=rest.id,
                restaurant_name=rest.name,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                spice_level=d.spice_level,
                allergens=d.allergens,
                unit_price=round(d.price, 2),
                quantity=ci.quantity,
                line_total=line,
                prep_minutes=d.prep_minutes,
            )
        )

    tax, delivery_fee, total = _compute_totals(subtotal)
    u_lat, u_lng = get_user_coordinates(user.lat, user.lng, user.city, rest.lat, rest.lng)
    eta = estimate_eta(rest.lat, rest.lng, u_lat, u_lng, prep_minutes=max_prep)
    exceeds_budget = user.budget is not None and total > user.budget
    req_hv = total > settings.high_value_order_threshold
    if exceeds_budget:
        warnings.append(f"Total ₹{total:.2f} exceeds your default budget of ₹{user.budget:.2f}.")
    if req_hv:
        warnings.append(
            f"Total ₹{total:.2f} exceeds ₹{settings.high_value_order_threshold:.0f}; extra confirmation is required."
        )

    return CartOut(
        user_id=user.id,
        restaurant_id=rest.id,
        restaurant_name=rest.name,
        restaurant_is_open=rest.is_open,
        items=out_items,
        item_count=sum(i.quantity for i in out_items),
        subtotal=round(subtotal, 2),
        tax=tax,
        delivery_fee=delivery_fee,
        total=total,
        estimated_eta_minutes=eta.eta_minutes,
        distance_km=eta.distance_km,
        prep_minutes=eta.prep_minutes,
        travel_minutes=eta.travel_minutes,
        budget_limit=user.budget,
        exceeds_budget=exceeds_budget,
        requires_high_value_confirmation=req_hv,
        safety_warnings=warnings,
    )


def view_cart(db: Session, user: User) -> CartOut:
    return _load_cart_out(db, user)


# Fixed striped lock pool prevents concurrent in-process cart additions from mixing
# restaurants on SQLite without unbounded memory growth; PostgreSQL also locks the User row.
_CART_STRIPE_LOCKS = [threading.Lock() for _ in range(64)]


def _cart_lock_for_user(user_id: str) -> threading.Lock:
    idx = hashlib.blake2b(user_id.encode("utf-8"), digest_size=1).digest()[0] % len(_CART_STRIPE_LOCKS)
    return _CART_STRIPE_LOCKS[idx]


def add_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
) -> CartOut:
    """Add a dish to the authenticated user's cart with strict safety enforcement."""
    if quantity < 1 or quantity > 50:
        raise CommerceError("Quantity must be between 1 and 50.", status_code=400, code="invalid_quantity")

    dish = db.scalar(
        select(Dish)
        .options(joinedload(Dish.restaurant))
        .where(Dish.id == dish_id.strip().upper())
    )
    if not dish:
        raise CommerceError(f"Dish '{dish_id}' not found.", status_code=404, code="dish_not_found")

    rest = dish.restaurant
    owner_id = current_owner_user_id.get() or user.id
    if not rest.is_open:
        emit_event(
            "cart_mutation",
            {"action": "add", "dish_id": dish.id, "quantity": quantity, "ok": False, "code": "restaurant_closed", "restaurant_id": rest.id},
            severity="warning",
            owner_user_id=owner_id,
        )
        raise CommerceError(
            f"Cannot add '{dish.name}': restaurant '{rest.name}' ({rest.id}) is currently closed.",
            status_code=400,
            code="restaurant_closed",
        )

    # Backend-enforced diet & allergen safety guardrails
    diet_ok, diet_reason = check_diet_compatibility(user.diet, dish.veg_type, dish.jain_friendly)
    if not diet_ok:
        emit_event(
            "cart_mutation",
            {"action": "add", "dish_id": dish.id, "quantity": quantity, "ok": False, "code": "diet_violation", "reason": diet_reason},
            severity="warning",
            owner_user_id=owner_id,
        )
        raise CommerceError(
            f"Blocked by dietary safety guardrail: '{dish.name}' cannot be added. {diet_reason}",
            status_code=400,
            code="diet_violation",
            details={"dish_id": dish.id, "user_diet": user.diet, "dish_veg_type": dish.veg_type},
        )

    allergen_ok, allergen_reason = check_allergen_safety(user.allergens, dish.allergens, dish_name=dish.name)
    if not allergen_ok:
        emit_event(
            "cart_mutation",
            {"action": "add", "dish_id": dish.id, "quantity": quantity, "ok": False, "code": "allergen_violation", "reason": allergen_reason},
            severity="warning",
            owner_user_id=owner_id,
        )
        raise CommerceError(
            f"Blocked by allergen safety guardrail: '{dish.name}' cannot be added. {allergen_reason}",
            status_code=400,
            code="allergen_violation",
            details={"dish_id": dish.id, "user_allergens": user.allergens, "dish_allergens": dish.allergens},
        )

    with _cart_lock_for_user(user.id):
        # Serialize concurrent transactions for this user on PostgreSQL (no-op on SQLite)
        db.execute(select(User.id).where(User.id == user.id).with_for_update()).first()
        existing_items = db.scalars(
            select(CartItem).where(CartItem.user_id == user.id)
        ).all()
        prev_item_count = sum(ci.quantity for ci in existing_items)
        replaced_existing = False

        if existing_items:
            if replace_cart:
                # Explicit replacement clears ALL existing items (same or different restaurant)
                for ci in existing_items:
                    db.delete(ci)
                db.flush()
                existing_items = []
                replaced_existing = True
            elif existing_items[0].restaurant_id != rest.id:
                other_rest = db.get(Restaurant, existing_items[0].restaurant_id)
                other_name = other_rest.name if other_rest else existing_items[0].restaurant_id
                raise CommerceError(
                    f"Your cart already contains items from '{other_name}'. Clear the cart or set replace_cart=true to order from '{rest.name}'.",
                    status_code=409,
                    code="multiple_restaurants",
                )

        existing = next((ci for ci in existing_items if ci.dish_id == dish.id), None)
        if existing:
            if existing.quantity + quantity > 50:
                raise CommerceError(
                    f"Cannot exceed maximum quantity of 50 per dish (currently {existing.quantity} in cart).",
                    status_code=400,
                    code="invalid_quantity",
                )
            existing.quantity = existing.quantity + quantity
            existing.updated_at = _utcnow()
        else:
            db.add(
                CartItem(
                    user_id=user.id,
                    dish_id=dish.id,
                    restaurant_id=rest.id,
                    quantity=quantity,
                )
            )

        db.flush()
        distinct_rests = db.scalars(
            select(CartItem.restaurant_id).where(CartItem.user_id == user.id).distinct()
        ).all()
        if len(distinct_rests) > 1:
            db.rollback()
            raise CommerceError(
                f"Your cart already contains items from another restaurant. Clear the cart or set replace_cart=true to order from '{rest.name}'.",
                status_code=409,
                code="multiple_restaurants",
            )

        db.commit()
    cart_out = _load_cart_out(db, user)
    emit_event(
        "cart_mutation",
        {
            "action": "add",
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant_id": rest.id,
            "quantity": quantity,
            "replace_cart": replace_cart,
            "replaced_existing": replaced_existing,
            "previous_item_count": prev_item_count,
            "ok": True,
            "item_count": cart_out.item_count,
            "total": cart_out.total,
        },
        severity="info",
        owner_user_id=owner_id,
    )
    return cart_out


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> CartOut:
    if quantity < 0 or quantity > 50:
        raise CommerceError("Quantity must be between 0 and 50.", status_code=400, code="invalid_quantity")

    ci = db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id,
            CartItem.dish_id == dish_id.strip().upper(),
        )
    )
    if not ci:
        raise CommerceError(f"Dish '{dish_id}' is not in your cart.", status_code=404, code="cart_item_not_found")

    action = "remove" if quantity == 0 else "update"
    if quantity == 0:
        db.delete(ci)
    else:
        ci.quantity = quantity
        ci.updated_at = _utcnow()
    db.commit()
    cart_out = _load_cart_out(db, user)
    emit_event(
        "cart_mutation",
        {
            "action": action,
            "dish_id": dish_id.strip().upper(),
            "quantity": quantity,
            "ok": True,
            "item_count": cart_out.item_count,
            "total": cart_out.total,
        },
        severity="info",
        owner_user_id=current_owner_user_id.get() or user.id,
    )
    return cart_out


def remove_from_cart(db: Session, user: User, dish_id: str) -> CartOut:
    return update_cart_item(db, user, dish_id, quantity=0)


def clear_cart(db: Session, user: User) -> CartOut:
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    removed = len(items)
    for ci in items:
        db.delete(ci)
    db.commit()
    cart_out = _load_cart_out(db, user)
    if removed > 0:
        emit_event(
            "cart_mutation",
            {"action": "clear", "removed_rows": removed, "ok": True, "item_count": 0, "total": 0.0},
            severity="info",
            owner_user_id=current_owner_user_id.get() or user.id,
        )
    return cart_out


def _validate_cart_for_order(
    cart: CartOut,
    user: User,
    max_total: Optional[float] = None,
    override_budget: bool = False,
    confirm_high_value: bool = False,
    require_high_value_flag: bool = False,
) -> dict[str, Any]:
    if not cart.items or not cart.restaurant_id:
        raise CommerceError("Your cart is empty. Add items before previewing or placing an order.", status_code=400, code="empty_cart")

    if not cart.restaurant_is_open:
        raise CommerceError(
            f"Restaurant '{cart.restaurant_name}' is currently closed and cannot accept orders.",
            status_code=400,
            code="restaurant_closed",
        )

    for item in cart.items:
        ok, reason = check_dish_safety(
            user_diet=user.diet,
            user_allergens=user.allergens,
            dish_veg_type=item.veg_type,
            dish_jain_friendly=item.jain_friendly,
            dish_allergens=item.allergens,
            dish_name=item.dish_name,
        )
        if not ok:
            raise CommerceError(
                f"Safety check failed for '{item.dish_name}': {reason}",
                status_code=400,
                code="safety_violation",
            )

    settings = get_settings()
    req_hv = cart.total > settings.high_value_order_threshold

    if require_high_value_flag:
        allowed, req_hv, budget_msg = check_budget_constraints(
            total=cart.total,
            user_budget=user.budget,
            explicit_max_total=max_total,
            confirm_high_value=confirm_high_value,
            override_budget=override_budget,
        )
        if not allowed:
            code = "high_value_confirmation_required" if req_hv and not confirm_high_value else "budget_exceeded"
            raise CommerceError(budget_msg or "Budget check failed.", status_code=400, code=code)
    else:
        # During preview: enforce explicit max_total or default budget unless override requested,
        # but allow generating a high-value preview so the user can review and explicitly confirm.
        effective_limit = max_total if max_total is not None else user.budget
        if effective_limit is not None and cart.total > effective_limit and not override_budget and not req_hv:
            raise CommerceError(
                f"Order total ₹{cart.total:.2f} exceeds budget limit of ₹{effective_limit:.2f}.",
                status_code=400,
                code="budget_exceeded",
            )

    return {
        "diet_ok": True,
        "user_diet": user.diet,
        "allergens_ok": True,
        "blocked_allergens": normalize_allergens(user.allergens),
        "restaurant_open": True,
        "budget_limit": max_total if max_total is not None else user.budget,
        "exceeds_user_budget": user.budget is not None and cart.total > user.budget,
        "requires_high_value_confirmation": req_hv,
        "high_value_threshold": settings.high_value_order_threshold,
    }


def preview_order(
    db: Session,
    user: User,
    delivery_address: Optional[str] = None,
    max_total: Optional[float] = None,
    override_budget: bool = False,
) -> OrderPreviewOut:
    """Validate cart, generate a single-use DB-backed confirmation ID bound to exact snapshot."""
    cart = _load_cart_out(db, user)
    constraints = _validate_cart_for_order(
        cart,
        user,
        max_total=max_total,
        override_budget=override_budget,
        require_high_value_flag=False,
    )

    address = (delivery_address or user.address or f"{user.city} City Center").strip()
    settings = get_settings()
    ttl = settings.confirmation_ttl_seconds
    expires_at = _utcnow() + timedelta(seconds=ttl)
    confirmation_id = f"cfm_{secrets.token_urlsafe(32)}"

    snap_hash = _snapshot_hash(
        user_id=user.id,
        restaurant_id=cart.restaurant_id or "",
        delivery_address=address,
        items=cart.items,
        total=cart.total,
    )
    snapshot_payload = {
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": cart.restaurant_name,
        "delivery_address": address,
        "city": user.city,
        "items": [i.model_dump() for i in cart.items],
        "subtotal": cart.subtotal,
        "tax": cart.tax,
        "delivery_fee": cart.delivery_fee,
        "total": cart.total,
        "distance_km": cart.distance_km or 0.0,
        "prep_minutes": cart.prep_minutes or 15,
        "travel_minutes": cart.travel_minutes or 10,
        "eta_minutes": cart.estimated_eta_minutes or 25,
        "override_budget": bool(override_budget),
    }

    confirmation = OrderConfirmation(
        id=confirmation_id,
        user_id=user.id,
        restaurant_id=cart.restaurant_id or "",
        snapshot_hash=snap_hash,
        snapshot_payload=snapshot_payload,
        subtotal=cart.subtotal,
        tax=cart.tax,
        delivery_fee=cart.delivery_fee,
        total=cart.total,
        eta_minutes=cart.estimated_eta_minutes or 25,
        delivery_address=address,
        requires_high_value_confirm=constraints["requires_high_value_confirmation"],
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()

    emit_event(
        "order_preview",
        {
            "restaurant_id": cart.restaurant_id or "",
            "restaurant_name": cart.restaurant_name or "",
            "item_count": cart.item_count,
            "total": cart.total,
            "eta_minutes": cart.estimated_eta_minutes or 25,
            "requires_high_value_confirmation": constraints["requires_high_value_confirmation"],
            "confirmation_id": confirmation_id,  # scrubbed automatically by redact_sensitive()
        },
        severity="info",
        owner_user_id=current_owner_user_id.get() or user.id,
    )

    msg = "Order preview ready. Review the details and confirm using confirmation_id to place the order."
    if constraints["requires_high_value_confirmation"]:
        msg = (
            f"HIGH-VALUE ORDER (₹{cart.total:.2f} > ₹{settings.high_value_order_threshold:.0f}): "
            "Explicit additional confirmation (confirm_high_value=true) is required to place this order."
        )
    elif constraints["exceeds_user_budget"]:
        msg = (
            f"Note: Order total ₹{cart.total:.2f} exceeds your default budget of ₹{user.budget:.2f}. "
            "Confirm only if you want to proceed."
        )

    return OrderPreviewOut(
        confirmation_id=confirmation_id,
        expires_at=expires_at,
        expires_in_seconds=ttl,
        restaurant_id=cart.restaurant_id or "",
        restaurant_name=cart.restaurant_name or "",
        delivery_address=address,
        city=user.city,
        items=cart.items,
        subtotal=cart.subtotal,
        tax=cart.tax,
        delivery_fee=cart.delivery_fee,
        total=cart.total,
        distance_km=cart.distance_km or 0.0,
        prep_minutes=cart.prep_minutes or 15,
        travel_minutes=cart.travel_minutes or 10,
        eta_minutes=cart.estimated_eta_minutes or 25,
        constraints_checked=constraints,
        requires_high_value_confirmation=constraints["requires_high_value_confirmation"],
        high_value_threshold=settings.high_value_order_threshold,
        message=msg,
    )


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    confirm_high_value: bool = False,
    notes: Optional[str] = None,
) -> OrderOut:
    """Atomically validate & consume a single-use confirmation ID and create the order once."""
    if not confirmation_id or not confirmation_id.strip():
        raise CommerceError(
            "A valid confirmation_id from preview_order is required before placing an order.",
            status_code=400,
            code="missing_confirmation_id",
        )

    cid = confirmation_id.strip()
    conf = db.get(OrderConfirmation, cid)
    if not conf:
        raise CommerceError(
            "Invalid or forged confirmation_id.",
            status_code=400,
            code="invalid_confirmation_id",
        )

    if conf.user_id != user.id:
        raise CommerceError(
            "This confirmation_id does not belong to the authenticated user.",
            status_code=403,
            code="forbidden_confirmation_id",
        )

    if conf.used_at is not None:
        raise CommerceError(
            "This confirmation_id has already been used.",
            status_code=409,
            code="reused_confirmation_id",
        )

    now = _utcnow()
    if conf.expires_at <= now:
        raise CommerceError(
            "This confirmation_id has expired. Please run preview_order again.",
            status_code=400,
            code="expired_confirmation_id",
        )

    # Verify the live cart still matches the exact confirmed snapshot
    cart = _load_cart_out(db, user)
    if not cart.items or not cart.restaurant_id:
        raise CommerceError(
            "Cart is empty or changed since preview_order. Please preview again.",
            status_code=400,
            code="cart_changed",
        )

    live_hash = _snapshot_hash(
        user_id=user.id,
        restaurant_id=cart.restaurant_id,
        delivery_address=conf.delivery_address,
        items=cart.items,
        total=cart.total,
    )
    if live_hash != conf.snapshot_hash:
        raise CommerceError(
            "Cart contents or totals have changed since preview_order. Please generate a new order preview.",
            status_code=409,
            code="cart_snapshot_mismatch",
        )

    # Revalidate all business & safety rules
    preview_override = bool((conf.snapshot_payload or {}).get("override_budget", False))
    _validate_cart_for_order(
        cart,
        user,
        confirm_high_value=confirm_high_value,
        override_budget=(preview_override or confirm_high_value),
        require_high_value_flag=True,
    )

    if conf.requires_high_value_confirm and not confirm_high_value:
        raise CommerceError(
            f"Order total ₹{cart.total:.2f} exceeds the ₹{get_settings().high_value_order_threshold:.0f} high-value threshold. "
            "Set confirm_high_value=true after obtaining explicit user confirmation.",
            status_code=400,
            code="high_value_confirmation_required",
        )

    # Atomic single-use + non-expired consumption inside a DB transaction
    order_id = f"ORD-{secrets.token_hex(6).upper()}"
    res = db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == cid,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.expires_at > now,
        )
        .values(used_at=now, order_id=order_id)
    )
    if res.rowcount != 1:
        db.rollback()
        raise CommerceError(
            "Confirmation token was already consumed or expired concurrently.",
            status_code=409,
            code="reused_confirmation_id",
        )

    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=cart.restaurant_id,
        confirmation_id=cid,
        status="PLACED",
        subtotal=cart.subtotal,
        tax=cart.tax,
        delivery_fee=cart.delivery_fee,
        total=cart.total,
        eta_minutes=cart.estimated_eta_minutes or 25,
        travel_minutes=cart.travel_minutes or 10,
        prep_minutes=cart.prep_minutes or 15,
        distance_km=cart.distance_km or 0.0,
        delivery_address=conf.delivery_address,
        city=user.city,
        notes=notes,
        high_value_confirmed=bool(conf.requires_high_value_confirm and confirm_high_value),
        created_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()

    for item in cart.items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                veg_type=item.veg_type or "unknown",
                jain_friendly=bool(item.jain_friendly),
                allergens=list(item.allergens or []),
                unit_price=item.unit_price,
                quantity=item.quantity,
                line_total=item.line_total,
            )
        )

    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status="PLACED",
            message=STATUS_MESSAGES["PLACED"],
            created_at=now,
        )
    )

    # Clear user's cart atomically in the same transaction
    cart_rows = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    for ci in cart_rows:
        db.delete(ci)

    db.commit()
    order_out = _order_to_out(db, _fetch_order_for_user(db, user, order.id))
    emit_event(
        "order_placed",
        {
            "order_id": order_out.id,
            "restaurant_id": order_out.restaurant_id,
            "restaurant_name": order_out.restaurant_name,
            "total": order_out.total,
            "status": order_out.status,
            "high_value_confirmed": order_out.high_value_confirmed,
        },
        severity="success",
        owner_user_id=current_owner_user_id.get() or user.id,
    )
    return order_out


def _fetch_order_for_user(db: Session, user: User, order_id: str) -> Order:
    order = db.scalar(
        select(Order)
        .options(
            joinedload(Order.items),
            joinedload(Order.events),
            joinedload(Order.restaurant),
        )
        .where(Order.id == order_id.strip())
    )
    if not order:
        raise CommerceError(f"Order '{order_id}' not found.", status_code=404, code="order_not_found")
    if order.user_id != user.id:
        raise CommerceError(
            "You do not have permission to access this order.",
            status_code=403,
            code="forbidden_order_access",
        )
    return order


def _order_to_out(db: Session, order: Order) -> OrderOut:
    order = sync_order_status(order, db)
    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else order.restaurant_id,
        status=order.status,
        subtotal=round(order.subtotal, 2),
        tax=round(order.tax, 2),
        delivery_fee=round(order.delivery_fee, 2),
        total=round(order.total, 2),
        eta_minutes=order.eta_minutes,
        travel_minutes=order.travel_minutes,
        prep_minutes=order.prep_minutes,
        distance_km=order.distance_km,
        delivery_address=order.delivery_address,
        city=order.city,
        notes=order.notes,
        high_value_confirmed=order.high_value_confirmed,
        cancelled_reason=order.cancelled_reason,
        items=[OrderItemOut.model_validate(i) for i in order.items],
        events=[StatusEventOut.model_validate(e) for e in order.events],
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


def list_orders(db: Session, user: User) -> List[OrderOut]:
    orders = db.scalars(
        select(Order)
        .options(
            joinedload(Order.items),
            joinedload(Order.events),
            joinedload(Order.restaurant),
        )
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
    ).unique().all()
    return [_order_to_out(db, o) for o in orders]


def get_order(db: Session, user: User, order_id: str) -> OrderOut:
    order = _fetch_order_for_user(db, user, order_id)
    return _order_to_out(db, order)


def track_order(db: Session, user: User, order_id: str) -> OrderTrackOut:
    order = _fetch_order_for_user(db, user, order_id)
    order = sync_order_status(order, db)
    idx = ORDER_LIFECYCLE.index(order.status) if order.status in ORDER_LIFECYCLE else -1
    return OrderTrackOut(
        order_id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else order.restaurant_id,
        status=order.status,
        status_index=idx,
        lifecycle=ORDER_LIFECYCLE,
        eta_minutes=order.eta_minutes,
        remaining_minutes=remaining_eta_minutes(order),
        delivery_address=order.delivery_address,
        total=round(order.total, 2),
        items=[OrderItemOut.model_validate(i) for i in order.items],
        events=[StatusEventOut.model_validate(e) for e in order.events],
        can_cancel=order.status in CANCELLABLE_STATUSES,
    )


def advance_order_status(db: Session, user: User, order_id: str) -> OrderTrackOut:
    order = _fetch_order_for_user(db, user, order_id)
    if order.status == "CANCELLED":
        raise CommerceError("Cannot advance a cancelled order.", status_code=400, code="order_cancelled")
    sync_order_status(order, db, advance_steps=1)
    return track_order(db, user, order_id)


def cancel_order(db: Session, user: User, order_id: str, reason: Optional[str] = None) -> CancelOrderOut:
    order = _fetch_order_for_user(db, user, order_id)
    order = sync_order_status(order, db)
    if order.status == "CANCELLED":
        raise CommerceError("Order is already cancelled.", status_code=409, code="already_cancelled")
    if order.status not in CANCELLABLE_STATUSES:
        raise CommerceError(
            f"Order cannot be cancelled while in status '{order.status}'.",
            status_code=400,
            code="cannot_cancel",
        )

    cancel_reason = (reason or "Cancelled by user").strip()
    now = _utcnow()
    order.status = "CANCELLED"
    order.cancelled_reason = cancel_reason
    order.updated_at = now
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status="CANCELLED",
            message=f"Order cancelled: {cancel_reason}",
            created_at=now,
        )
    )
    db.commit()

    emit_event(
        "order_cancelled",
        {
            "order_id": order.id,
            "restaurant_id": order.restaurant_id,
            "status": "CANCELLED",
            "reason": cancel_reason,
            "refund_amount": round(order.total, 2),
        },
        severity="warning",
        owner_user_id=current_owner_user_id.get() or user.id,
    )

    return CancelOrderOut(
        order_id=order.id,
        status="CANCELLED",
        cancelled_reason=cancel_reason,
        refund_amount=round(order.total, 2),
        message=f"Order {order.id} cancelled successfully. Refund of ₹{order.total:.2f} initiated.",
    )
