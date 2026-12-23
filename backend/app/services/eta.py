"""Deterministic distance-based delivery ETA estimation model.

Model:
    distance_km = Haversine(restaurant_lat, restaurant_lng, user_lat, user_lng)
    road_distance_km = distance_km * ROAD_FACTOR  (1.25 urban road winding factor)
    travel_minutes = DISPATCH_OVERHEAD_MIN + ceil(road_distance_km / AVG_SPEED_KM_PER_MIN)
    ETA = prep_minutes + travel_minutes

Constants:
    EARTH_RADIUS_KM = 6371.0
    ROAD_FACTOR = 1.25
    AVG_SPEED_KMH = 24.0 km/h (0.4 km/min urban bike/scooter average)
    DISPATCH_OVERHEAD_MIN = 4 minutes (rider assignment & pickup)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Tuple

from app.config import CITY_DEFAULT_COORDS

EARTH_RADIUS_KM = 6371.0
ROAD_FACTOR = 1.25
AVG_SPEED_KMH = 24.0
AVG_SPEED_KM_PER_MIN = AVG_SPEED_KMH / 60.0  # 0.4 km/min
DISPATCH_OVERHEAD_MIN = 4
MIN_TRAVEL_MINUTES = 5
MAX_TRAVEL_MINUTES = 75


@dataclass(frozen=True)
class ETAResult:
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    eta_minutes: int


def get_user_coordinates(
    user_lat: Optional[float],
    user_lng: Optional[float],
    city: Optional[str],
    fallback_lat: Optional[float] = None,
    fallback_lng: Optional[float] = None,
) -> Tuple[float, float]:
    if user_lat is not None and user_lng is not None:
        return (user_lat, user_lng)
    if city:
        for known_city, coords in CITY_DEFAULT_COORDS.items():
            if known_city.lower() == city.strip().lower():
                return coords
    if fallback_lat is not None and fallback_lng is not None:
        return (fallback_lat, fallback_lng)
    return CITY_DEFAULT_COORDS["Bengaluru"]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r_lat1 = math.radians(lat1)
    r_lng1 = math.radians(lng1)
    r_lat2 = math.radians(lat2)
    r_lng2 = math.radians(lng2)
    d_lat = r_lat2 - r_lat1
    d_lng = r_lng2 - r_lng1
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(r_lat1) * math.cos(r_lat2) * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def estimate_eta(
    rest_lat: float,
    rest_lng: float,
    user_lat: float,
    user_lng: float,
    prep_minutes: int = 15,
) -> ETAResult:
    straight_km = haversine_km(rest_lat, rest_lng, user_lat, user_lng)
    road_km = straight_km * ROAD_FACTOR
    travel = DISPATCH_OVERHEAD_MIN + math.ceil(road_km / AVG_SPEED_KM_PER_MIN)
    travel = max(MIN_TRAVEL_MINUTES, min(MAX_TRAVEL_MINUTES, travel))
    prep = max(5, int(prep_minutes))
    return ETAResult(
        distance_km=round(road_km, 2),
        prep_minutes=prep,
        travel_minutes=travel,
        eta_minutes=prep + travel,
    )
