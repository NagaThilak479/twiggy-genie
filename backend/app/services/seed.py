"""Idempotent dataset importer preserving exact original IDs and field values."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.entities import Dish, Restaurant

logger = logging.getLogger(__name__)


def seed_database(db: Session, dataset_dir: Path | None = None, force: bool = False) -> Dict[str, int]:
    """Load restaurants.json and dishes.json into the database.

    Preserves exact IDs (R001..R120, D0001..D3000) and verbatim descriptions
    (including prompt-injection test strings, which are treated as untrusted data).
    """
    settings = get_settings()
    base = dataset_dir or settings.dataset_path

    rest_file = base / "restaurants.json"
    dish_file = base / "dishes.json"
    if not rest_file.exists() or not dish_file.exists():
        raise FileNotFoundError(
            f"Dataset files not found in {base}. Expected restaurants.json and dishes.json."
        )

    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        # Serialize concurrent seed attempts across replicas/workers on PostgreSQL
        db.execute(text("SELECT pg_advisory_xact_lock(728194021)"))

    existing_rests = db.scalar(select(func.count(Restaurant.id))) or 0
    existing_dishes = db.scalar(select(func.count(Dish.id))) or 0

    if not force and existing_rests >= 120 and existing_dishes >= 3000:
        logger.info("Database already seeded (%d restaurants, %d dishes).", existing_rests, existing_dishes)
        return {"restaurants": existing_rests, "dishes": existing_dishes, "inserted_restaurants": 0, "inserted_dishes": 0}

    with rest_file.open("r", encoding="utf-8") as f:
        restaurants_data = json.load(f)
    with dish_file.open("r", encoding="utf-8") as f:
        dishes_data = json.load(f)

    existing_rest_ids = set(db.scalars(select(Restaurant.id)).all())
    existing_dish_ids = set(db.scalars(select(Dish.id)).all())

    inserted_rests = 0
    for r in restaurants_data:
        rid = str(r["id"])
        if rid in existing_rest_ids:
            if force:
                obj = db.get(Restaurant, rid)
                if obj:
                    obj.name = str(r["name"])
                    obj.city = str(r["city"])
                    obj.cuisine = str(r["cuisine"])
                    obj.description = str(r.get("description") or "")
                    obj.lat = float(r["lat"])
                    obj.lng = float(r["lng"])
                    obj.rating = float(r["rating"])
                    obj.open_hours = str(r.get("open_hours") or "10:00-23:00")
                    obj.is_open = bool(r.get("is_open", True))
                    obj.price_band = int(r.get("price_band", 2))
            continue
        db.add(
            Restaurant(
                id=rid,
                name=str(r["name"]),
                city=str(r["city"]),
                cuisine=str(r["cuisine"]),
                description=str(r.get("description") or ""),
                lat=float(r["lat"]),
                lng=float(r["lng"]),
                rating=float(r["rating"]),
                open_hours=str(r.get("open_hours") or "10:00-23:00"),
                is_open=bool(r.get("is_open", True)),
                price_band=int(r.get("price_band", 2)),
            )
        )
        inserted_rests += 1

    db.flush()

    inserted_dishes = 0
    for d in dishes_data:
        did = str(d["id"])
        allergens = d.get("allergens")
        if allergens is not None:
            allergens = [str(a).strip().lower() for a in allergens if str(a).strip()]
        if did in existing_dish_ids:
            if force:
                obj = db.get(Dish, did)
                if obj:
                    obj.restaurant_id = str(d["restaurant_id"])
                    obj.name = str(d["name"])
                    obj.veg_type = d.get("veg_type")
                    obj.jain_friendly = d.get("jain_friendly")
                    obj.spice_level = int(d.get("spice_level", 0))
                    obj.allergens = allergens
                    obj.price = float(d["price"])
                    obj.prep_minutes = int(d.get("prep_minutes", 15))
                    obj.rating = float(d.get("rating", 4.0))
            continue
        db.add(
            Dish(
                id=did,
                restaurant_id=str(d["restaurant_id"]),
                name=str(d["name"]),
                veg_type=d.get("veg_type"),
                jain_friendly=d.get("jain_friendly"),
                spice_level=int(d.get("spice_level", 0)),
                allergens=allergens,
                price=float(d["price"]),
                prep_minutes=int(d.get("prep_minutes", 15)),
                rating=float(d.get("rating", 4.0)),
            )
        )
        inserted_dishes += 1

    db.commit()
    total_rests = db.scalar(select(func.count(Restaurant.id))) or 0
    total_dishes = db.scalar(select(func.count(Dish.id))) or 0
    logger.info("Seeded DB: %d restaurants (+%d), %d dishes (+%d).", total_rests, inserted_rests, total_dishes, inserted_dishes)
    return {
        "restaurants": total_rests,
        "dishes": total_dishes,
        "inserted_restaurants": inserted_rests,
        "inserted_dishes": inserted_dishes,
    }
