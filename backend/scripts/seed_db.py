"""CLI script to initialize the database and seed the Twiggy Genie dataset."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal, init_db
from app.services.seed import seed_database


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize and seed Twiggy Genie database.")
    parser.add_argument("--force", action="store_true", help="Re-update existing restaurant/dish records.")
    parser.add_argument("--dataset-dir", type=str, default=None, help="Override path to twiggy_genie_v1 directory.")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as db:
        result = seed_database(
            db,
            dataset_dir=Path(args.dataset_dir) if args.dataset_dir else None,
            force=args.force,
        )
    print(f"Seed complete: {result}")


if __name__ == "__main__":
    main()
