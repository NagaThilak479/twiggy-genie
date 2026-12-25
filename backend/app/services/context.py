"""Time-of-day (IST) and live Open-Meteo weather context helper for Genie."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.config import CITY_DEFAULT_COORDS

IST = timezone(timedelta(hours=5, minutes=30))
WEATHER_CACHE_TTL_SECONDS = 900.0  # 15 minutes per city
WEATHER_TIMEOUT_SECONDS = 2.0

_weather_lock = threading.Lock()
_weather_cache: Dict[str, tuple[float, Optional[Dict[str, Any]]]] = {}


def _wmo_condition(code: Optional[int]) -> tuple[str, bool]:
    """Map Open-Meteo WMO weather_code to (label, is_rainy)."""
    if code is None:
        return "Clear", False
    if code == 0:
        return "Clear", False
    if code in (1, 2, 3):
        return "Partly Cloudy", False
    if code in (45, 48):
        return "Foggy", False
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return "Rainy", True
    if code in (71, 73, 75, 77, 85, 86):
        return "Cool", False
    if code in (95, 96, 99):
        return "Stormy", True
    return "Clear", False


def get_ist_time_slot(now: Optional[datetime] = None) -> str:
    """Return IST time-of-day meal slot."""
    if now is None:
        dt = datetime.now(IST)
    elif now.tzinfo is None:
        dt = now.replace(tzinfo=timezone.utc).astimezone(IST)
    else:
        dt = now.astimezone(IST)
    h = dt.hour
    if 5 <= h < 11:
        return "Breakfast"
    if 11 <= h < 16:
        return "Lunch"
    if 16 <= h < 19:
        return "Evening Snacks"
    if 19 <= h < 23:
        return "Dinner"
    return "Late Night"


def clear_weather_cache() -> None:
    with _weather_lock:
        _weather_cache.clear()


def fetch_city_weather(city: str) -> Optional[Dict[str, Any]]:
    """Fetch current temperature & condition from free Open-Meteo API with 15m cache and 2s timeout."""
    key = (city or "").strip().lower()
    if not key:
        return None
    coords = None
    for name, val in CITY_DEFAULT_COORDS.items():
        if name.lower() == key:
            coords = val
            break
    if coords is None:
        return None

    now = time.monotonic()
    with _weather_lock:
        cached = _weather_cache.get(key)
        if cached and (now - cached[0]) < WEATHER_CACHE_TTL_SECONDS:
            return cached[1]

    lat, lng = coords
    url = "https://api.open-meteo.com/v1/forecast"
    weather: Optional[Dict[str, Any]] = None
    try:
        with httpx.Client(timeout=WEATHER_TIMEOUT_SECONDS) as client:
            resp = client.get(
                url,
                params={
                    "latitude": lat,
                    "longitude": lng,
                    "current": "temperature_2m,weather_code",
                },
            )
            if resp.status_code == 200:
                cur = (resp.json() or {}).get("current") or {}
                temp_raw = cur.get("temperature_2m")
                code_raw = cur.get("weather_code")
                cond, is_rainy = _wmo_condition(int(code_raw) if code_raw is not None else None)
                if temp_raw is not None:
                    weather = {
                        "temp_c": round(float(temp_raw)),
                        "condition": cond,
                        "is_rainy": is_rainy,
                    }
    except Exception:
        weather = None

    with _weather_lock:
        _weather_cache[key] = (now, weather)
    return weather


def get_contextual_suggestions(
    city: str,
    diet: str = "veg",
    now: Optional[datetime] = None,
    weather_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return IST time-of-day + weather contextual greeting and starter prompt suggestions."""
    clean_city = (city or "Bengaluru").strip()
    slot = get_ist_time_slot(now)
    weather = weather_override if weather_override is not None else fetch_city_weather(clean_city)

    is_rainy = bool(weather and weather.get("is_rainy"))
    temp_c = weather.get("temp_c") if weather else None
    condition = weather.get("condition") if weather else None

    if is_rainy:
        craving = "something hot & comforting?"
        prompt_hint = "Find something warm and comforting"
    elif slot == "Breakfast":
        craving = "fresh idli sambar or dosa?"
        prompt_hint = "Order idli sambar for breakfast"
    elif slot == "Lunch":
        craving = "a quick lunch under ₹300?"
        prompt_hint = "Find a quick lunch under ₹300"
    elif slot == "Evening Snacks":
        craving = "craving chaat & crispy snacks?"
        prompt_hint = "Show me tasty evening snacks under ₹250"
    elif slot == "Dinner":
        craving = "a hearty dinner tonight?"
        prompt_hint = "Suggest dinner based on my preferences"
    else:
        craving = "a late-night bite?"
        prompt_hint = "Find something quick open right now"

    if weather and temp_c is not None and condition:
        headline = f"{temp_c}°C {condition} · {slot} in {clean_city} — {craving}"
    else:
        headline = f"{slot} in {clean_city} — {craving}"

    prompts: List[str] = [prompt_hint]
    if (diet or "").lower() == "jain":
        prompts.append("Get me a light Jain meal")
    else:
        prompts.append("Kuch spicy veg bhejo under ₹300")

    return {
        "city": clean_city,
        "time_slot": slot,
        "temp_c": temp_c,
        "condition": condition,
        "is_rainy": is_rainy,
        "weather_available": weather is not None,
        "headline": headline,
        "prompts": prompts,
    }
