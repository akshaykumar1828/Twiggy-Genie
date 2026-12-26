"""Read-only database check. Run from the project root: python check_db.py"""
import os
from datetime import datetime

from backend.app.database import SessionLocal, engine
from backend.app.models import Restaurant, Dish, User
from backend.app.services.commerce import search_restaurants_service

print("Database :", engine.url.render_as_string(hide_password=True))
print("Time now :", datetime.now().strftime("%H:%M"), "| ENFORCE_HOURS =", os.getenv("ENFORCE_HOURS", "(not set)"))

with SessionLocal() as db:
    print("Total    :", db.query(Restaurant).count(), "restaurants,", db.query(Dish).count(), "dishes")

    city = db.query(Restaurant).filter(Restaurant.city.ilike("Hyderabad"))
    print("Hyderabad:", city.count(), "restaurants,", city.filter(Restaurant.is_open.is_(True)).count(), "marked open")

    idli = (db.query(Dish).join(Restaurant)
            .filter(Restaurant.city.ilike("Hyderabad"), Dish.name.ilike("%idli sambar%")))
    print("Idli Sambar dishes in Hyderabad:", idli.count())
    for d in idli.limit(5):
        print(f"   {d.name} | {d.restaurant.name} | Rs {d.price} | {d.restaurant.open_hours} | open={d.restaurant.is_open}")

    user = (db.query(User).filter(User.city.ilike("Hyderabad"), User.is_eval_user.is_(False))
            .order_by(User.created_at.desc()).first())
    if not user:
        print("No Hyderabad user found.")
    else:
        print("Your user:", user.city, "|", user.diet, "| budget", user.default_budget, "| allergens", user.allergens)
        found = search_restaurants_service(db, user, dish_terms=["idli", "sambar"], limit=50)
        print("What the chat search returns:", found["count"], "restaurants")
    db.rollback()