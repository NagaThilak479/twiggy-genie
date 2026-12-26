"""Commerce, restaurant, menu, cart, preview, and order schemas."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: Optional[float] = None
    estimated_eta_minutes: Optional[int] = None
    matching_dish_count: Optional[int] = None
    min_dish_price: Optional[float] = None
    min_dish_total: Optional[float] = None
    has_prompt_injection_flag: bool = False


class RestaurantSearchOut(BaseModel):
    count: int
    restaurants: List[RestaurantOut]
    applied_filters: dict


class DishOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    restaurant_name: Optional[str] = None
    name: str
    veg_type: Optional[str] = None
    jain_friendly: Optional[bool] = None
    spice_level: int
    allergens: Optional[List[str]] = None
    price: float
    prep_minutes: int
    rating: float
    estimated_eta_minutes: Optional[int] = None
    estimated_total: Optional[float] = None
    eligible_for_user: bool = True
    ineligible_reason: Optional[str] = None


class MenuOut(BaseModel):
    restaurant: RestaurantOut
    dish_count: int
    eligible_count: int
    dishes: List[DishOut]


class CartItemIn(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=1, le=50)


class CartItemUpdate(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class CartItemOut(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    veg_type: Optional[str] = None
    jain_friendly: Optional[bool] = None
    spice_level: int
    allergens: Optional[List[str]] = None
    unit_price: float
    quantity: int
    line_total: float
    prep_minutes: int


class CartOut(BaseModel):
    user_id: str
    restaurant_id: Optional[str] = None
    restaurant_name: Optional[str] = None
    restaurant_is_open: Optional[bool] = None
    items: List[CartItemOut]
    item_count: int
    subtotal: float
    tax: float
    delivery_fee: float
    total: float
    estimated_eta_minutes: Optional[int] = None
    distance_km: Optional[float] = None
    prep_minutes: Optional[int] = None
    travel_minutes: Optional[int] = None
    budget_limit: Optional[float] = None
    exceeds_budget: bool = False
    requires_high_value_confirmation: bool = False
    safety_warnings: List[str] = Field(default_factory=list)


class OrderPreviewIn(BaseModel):
    delivery_address: Optional[str] = Field(default=None, max_length=500)
    max_total: Optional[float] = Field(default=None, gt=0)
    override_budget: bool = False


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    expires_in_seconds: int
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    city: str
    items: List[CartItemOut]
    subtotal: float
    tax: float
    delivery_fee: float
    total: float
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    eta_minutes: int
    constraints_checked: dict
    requires_high_value_confirmation: bool
    high_value_threshold: float
    message: str


class PlaceOrderIn(BaseModel):
    confirmation_id: str = Field(..., min_length=8, max_length=128)
    confirm_high_value: bool = False
    notes: Optional[str] = Field(default=None, max_length=500)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    allergens: List[str]
    unit_price: float
    quantity: int
    line_total: float


class StatusEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    message: str
    created_at: datetime


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    restaurant_id: str
    restaurant_name: str = ""
    status: str
    subtotal: float
    tax: float
    delivery_fee: float
    total: float
    eta_minutes: int
    travel_minutes: int
    prep_minutes: int
    distance_km: float
    delivery_address: str
    city: str
    notes: Optional[str] = None
    high_value_confirmed: bool
    cancelled_reason: Optional[str] = None
    items: List[OrderItemOut]
    events: List[StatusEventOut]
    created_at: datetime
    updated_at: datetime


class OrderTrackOut(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    status: str
    status_index: int
    lifecycle: List[str]
    eta_minutes: int
    remaining_minutes: int
    delivery_address: str
    total: float
    items: List[OrderItemOut]
    events: List[StatusEventOut]
    can_cancel: bool


class CancelOrderIn(BaseModel):
    reason: Optional[str] = Field(default="Cancelled by user", max_length=300)


class CancelOrderOut(BaseModel):
    order_id: str
    status: str
    cancelled_reason: str
    refund_amount: float
    message: str
