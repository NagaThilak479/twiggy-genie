"""REST Commerce API router delegating strictly to services.commerce."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.security import get_current_user
from app.database import get_db
from app.models.entities import User
from app.schemas.commerce import (
    CancelOrderIn,
    CancelOrderOut,
    CartItemIn,
    CartItemUpdate,
    CartOut,
    DishOut,
    MenuOut,
    OrderOut,
    OrderPreviewIn,
    OrderPreviewOut,
    OrderTrackOut,
    PlaceOrderIn,
    RestaurantSearchOut,
)
from app.services import commerce
from app.services.commerce import CommerceError

router = APIRouter(prefix="/api", tags=["commerce"])


def _handle_error(exc: CommerceError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"message": exc.message, "code": exc.code, "details": exc.details},
    )


@router.get("/restaurants", response_model=RestaurantSearchOut)
def search_restaurants(
    query: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    veg_only: Optional[bool] = Query(default=None),
    jain_only: Optional[bool] = Query(default=None),
    max_price: Optional[float] = Query(default=None, gt=0),
    max_price_band: Optional[int] = Query(default=None, ge=1, le=4),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    max_eta_minutes: Optional[int] = Query(default=None, gt=0),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    open_only: bool = Query(default=True),
    respect_user_profile: bool = Query(default=True),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RestaurantSearchOut:
    return commerce.search_restaurants(
        db=db,
        user=current_user,
        query=query,
        cuisine=cuisine,
        city=city,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        max_price_band=max_price_band,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        min_spice=min_spice,
        max_spice=max_spice,
        open_only=open_only,
        respect_user_profile=respect_user_profile,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
def get_menu(
    restaurant_id: str,
    only_eligible: bool = Query(default=False),
    query: Optional[str] = Query(default=None),
    max_price: Optional[float] = Query(default=None, gt=0),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MenuOut:
    try:
        return commerce.get_menu(
            db=db,
            user=current_user,
            restaurant_id=restaurant_id,
            only_eligible=only_eligible,
            query=query,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
        )
    except CommerceError as exc:
        raise _handle_error(exc)


@router.get("/dishes/{dish_id}", response_model=DishOut)
def get_dish(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DishOut:
    try:
        return commerce.get_dish(db=db, user=current_user, dish_id=dish_id)
    except CommerceError as exc:
        raise _handle_error(exc)


@router.get("/cart", response_model=CartOut)
def view_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    return commerce.view_cart(db=db, user=current_user)


@router.post("/cart/items", response_model=CartOut)
def add_cart_item(
    payload: CartItemIn,
    replace_cart: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    try:
        return commerce.add_to_cart(
            db=db,
            user=current_user,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
            replace_cart=replace_cart,
        )
    except CommerceError as exc:
        raise _handle_error(exc)


@router.put("/cart/items/{dish_id}", response_model=CartOut)
@router.patch("/cart/items/{dish_id}", response_model=CartOut)
def update_cart_item(
    dish_id: str,
    payload: CartItemUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    try:
        return commerce.update_cart_item(db=db, user=current_user, dish_id=dish_id, quantity=payload.quantity)
    except CommerceError as exc:
        raise _handle_error(exc)


@router.delete("/cart/items/{dish_id}", response_model=CartOut)
def remove_cart_item(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    try:
        return commerce.remove_from_cart(db=db, user=current_user, dish_id=dish_id)
    except CommerceError as exc:
        raise _handle_error(exc)


@router.delete("/cart", response_model=CartOut)
def clear_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    return commerce.clear_cart(db=db, user=current_user)


@router.post("/orders/preview", response_model=OrderPreviewOut)
def preview_order(
    payload: OrderPreviewIn | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewOut:
    req = payload or OrderPreviewIn()
    try:
        return commerce.preview_order(
            db=db,
            user=current_user,
            delivery_address=req.delivery_address,
            max_total=req.max_total,
            override_budget=req.override_budget,
        )
    except CommerceError as exc:
        raise _handle_error(exc)


@router.post("/orders", response_model=OrderOut, status_code=201)
def place_order(
    payload: PlaceOrderIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    try:
        return commerce.place_order(
            db=db,
            user=current_user,
            confirmation_id=payload.confirmation_id,
            confirm_high_value=payload.confirm_high_value,
            notes=payload.notes,
        )
    except CommerceError as exc:
        raise _handle_error(exc)


@router.get("/orders", response_model=List[OrderOut])
def list_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[OrderOut]:
    return commerce.list_orders(db=db, user=current_user)


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    try:
        return commerce.get_order(db=db, user=current_user, order_id=order_id)
    except CommerceError as exc:
        raise _handle_error(exc)


@router.get("/orders/{order_id}/track", response_model=OrderTrackOut)
def track_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderTrackOut:
    try:
        return commerce.track_order(db=db, user=current_user, order_id=order_id)
    except CommerceError as exc:
        raise _handle_error(exc)


@router.post("/orders/{order_id}/advance", response_model=OrderTrackOut)
def advance_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderTrackOut:
    try:
        return commerce.advance_order_status(db=db, user=current_user, order_id=order_id)
    except CommerceError as exc:
        raise _handle_error(exc)


@router.post("/orders/{order_id}/cancel", response_model=CancelOrderOut)
def cancel_order(
    order_id: str,
    payload: CancelOrderIn | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CancelOrderOut:
    try:
        reason = payload.reason if payload else None
        return commerce.cancel_order(db=db, user=current_user, order_id=order_id, reason=reason)
    except CommerceError as exc:
        raise _handle_error(exc)
