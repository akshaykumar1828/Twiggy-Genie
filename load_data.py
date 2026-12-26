"""Copy data/*.json into the app database. Run from the project root: python load_data.py"""
import json
from pathlib import Path

from backend.app.database import Base, engine, SessionLocal
from backend.app.models import Restaurant, Dish


def read(name):
    return json.loads((Path("data") / name).read_text(encoding="utf-8"))


restaurants, dishes = read("restaurants.json"), read("dishes.json")
print(f"In data folder: {len(restaurants)} restaurants, {len(dishes)} dishes")

Base.metadata.create_all(engine)
with SessionLocal.begin() as db:
    if db.query(Restaurant).count() or db.query(Dish).count():
        raise SystemExit("The database already has a catalogue. Nothing changed.")
    db.add_all(Restaurant(**row) for row in restaurants)
    db.flush()
    db.add_all(Dish(**row) for row in dishes)

with SessionLocal() as db:
    print(f"In database now: {db.query(Restaurant).count()} restaurants, {db.query(Dish).count()} dishes")