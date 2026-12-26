"""Run from the project root: python test_chat.py  (no server or login needed)"""
import asyncio
import json

from langchain_groq import ChatGroq

from backend.app.config import get_settings
from backend.app.services.commerce import DELIVERY
from backend.app.services.guardrails import (CITY_CENTERS, estimate_eta_minutes,
                                              find_allergen_conflicts, is_dish_diet_allowed)
from genie.agent import invoke
from genie.understand import MENU_PATH, search, understand, words

CITY, BUDGET = "Hyderabad", 500
DIET, ALLERGENS = "nonveg", set()  # e.g. "jain", {"peanut"}
LAT, LNG = CITY_CENTERS[CITY.casefold()]
DISHES = json.loads(MENU_PATH.read_text(encoding="utf-8"))
RESTAURANTS = json.loads(MENU_PATH.with_name("restaurants.json").read_text(encoding="utf-8"))


async def call(name, args):
    """Stand-in for the server search, using the dataset and your app's own rules."""
    venues = []
    for place in RESTAURANTS:
        if place["city"] != args["city"] or not place["is_open"]:
            continue
        found = [dict(d, eta_minutes=estimate_eta_minutes(
                     d["prep_minutes"], LAT, LNG, place["lat"], place["lng"])) for d in DISHES
                 if d["restaurant_id"] == place["id"] and d["price"] <= args["max_price"]
                 and set(args["dish_terms"]) <= set(words(d["name"]))
                 and is_dish_diet_allowed(DIET, d["veg_type"], d["jain_friendly"])
                 and not find_allergen_conflicts(ALLERGENS, d["allergens"])]
        venues.append(dict(place, matching_dishes=found))
    return {"restaurants": venues}


async def main():
    settings = get_settings()
    model = ChatGroq(api_key=settings.groq_api_key, model=settings.groq_model,
                     temperature=0, timeout=15, max_retries=0, max_tokens=2048,
                     reasoning_effort="low")
    # Sample user. Change these to test other profiles.
    context = {"city": CITY, "budget": BUDGET, "diet": DIET, "allergens": sorted(ALLERGENS)}
    history = []
    print("Type a message, or 'exit' to stop.")
    while (message := input("\nYou: ").strip()).lower() != "exit":
        if not message:
            continue
        try:
            plan = await understand(model, invoke, message, context, history)
        except Exception as exc:
            print("Error:", type(exc).__name__, exc)
            continue
        if plan is None:
            print("The model's answer could not be read.")
            continue
        print("Action:", plan.action)
        cards = []
        if plan.action == "recommend" and plan.dishes:
            cart = {"items": [], "subtotal": 0}
            cards, _ = await search(plan, call, CITY, cart, BUDGET, DELIVERY)
        print("Genie :", plan.reply)
        for c in cards:
            print(f"  - {c['name']} at {c['restaurant']}: Rs {c['price']}, "
                  f"about {c['eta_minutes']} min, rating {c['rating']}")
        history.append({"request": message, "response": plan.reply})
        if cards:
            keys = ("name", "restaurant", "price", "eta_minutes", "rating", "spice_level", "allergens")
            context["displayed"] = [{k: c.get(k) for k in keys} for c in cards]
        if plan.action == "recommend":
            context["saved_request"] = plan.request
            print("Saved :", plan.request)


asyncio.run(main())