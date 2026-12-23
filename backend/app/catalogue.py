"""Provision only empty databases and preserve operator changes on restart."""
import json
from sqlalchemy import select, text

from backend.app.database import Base, engine, SessionLocal
from backend.app.models import Dish, Restaurant
from scripts.catalogue import ROOT, verify


def provision():
    def read(name):
        return json.loads(verify(name, (ROOT / name).read_bytes()))

    venues = read("restaurants.json")
    dishes = read("dishes.json")
    Base.metadata.create_all(engine)
    with SessionLocal.begin() as db:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("LOCK TABLE restaurants, dishes IN SHARE ROW EXCLUSIVE MODE"))
        existing = set(db.scalars(select(Restaurant.id)))
        current = set(db.scalars(select(Dish.id)))
        if existing or current:
            if existing != {v["id"] for v in venues} or current != {d["id"] for d in dishes}:
                raise RuntimeError("Catalogue mismatch. Check DATABASE_URL and the v1 seed data.")
            return
        db.add_all(Restaurant(**venue) for venue in venues)
        db.flush()
        db.add_all(Dish(**dish) for dish in dishes)


if __name__ == "__main__":
    provision()
    print("Catalogue ready: 120 restaurants and 3,000 dishes")
