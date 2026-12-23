import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.app.database import Base, SessionLocal, engine
from backend.app.models import Dish, Restaurant

DATA_DIR = ROOT / "data" / "raw" / "twiggy_genie_v1"


def seed() -> None:
    Base.metadata.create_all(bind=engine)

    restaurants_data = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes_data = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))

    with SessionLocal() as db:
        for r in restaurants_data:
            existing = db.get(Restaurant, r["id"])
            if not existing:
                db.add(
                    Restaurant(
                        id=r["id"],
                        name=r["name"],
                        city=r["city"],
                        cuisine=r["cuisine"],
                        description=r.get("description", ""),
                        lat=float(r["lat"]),
                        lng=float(r["lng"]),
                        rating=float(r["rating"]),
                        open_hours=r["open_hours"],
                        is_open=bool(r["is_open"]),
                        price_band=int(r.get("price_band", 2)),
                    )
                )
        db.commit()

        for d in dishes_data:
            existing = db.get(Dish, d["id"])
            if not existing:
                db.add(
                    Dish(
                        id=d["id"],
                        restaurant_id=d["restaurant_id"],
                        name=d["name"],
                        veg_type=d["veg_type"].strip().lower(),
                        jain_friendly=bool(d.get("jain_friendly", False)),
                        spice_level=int(d.get("spice_level", 1)),
                        allergens=[a.strip().lower() for a in d.get("allergens", [])],
                        price=int(d["price"]),
                        prep_minutes=int(d["prep_minutes"]),
                        rating=float(d["rating"]),
                    )
                )
        db.commit()

        r_count = db.query(Restaurant).count()
        d_count = db.query(Dish).count()
        print(f"Seed complete: {r_count} restaurants, {d_count} dishes.")


if __name__ == "__main__":
    seed()