"""Extract search slots from user text. Never use generated prose as a product source."""
import re

from backend.app.models import CheckoutState, Dish, Restaurant
from backend.app.services.commerce import DELIVERY
from backend.app.services.constraints import ALIASES

MEALS = {"breakfast", "lunch", "dinner"}
SPICE = {"mild": (0, 2), "medium": (2, 3), "moderate": (2, 3), "spicy": (4, 5)}
ACTION = re.compile(r"\b(order|add|buy|get me|swap|replace|remove|cancel|track|checkout|cart|from|for (?:\d+|two|three|four))\b")
FILLER = set("""
a an the me i we am are is was would could can you your my our any some something
want need like prefer better be will have please for to of in with on within only
suggest recommend list show find give looking options option choices available
food dishes dish meal meals what which do how about instead now today total budget
under below max up rs rupees minutes minute mins min vegetarian veg nonveg jain
eggetarian spice spicy medium mild moderately moderate and it this that sounds good
""".split())


def search_slots(db, uid, text, history):
    if ACTION.search(text) or re.search(r"\b(?:or|don't|never|not|without changing)\b", text):
        return None
    prior = db.get(CheckoutState, uid).constraints.get("search") if history else None
    if prior and re.search(r"\b(?:preferences|recommendations?|recommend|suggestions?|favorites?)\b", text):
        if not set(re.findall(r"[a-z]+", text)) - FILLER - {"preferences", "recommendation", "recommendations",
                                                          "suggestions", "suggestion", "favorites", "favorite"}:
            return prior
    fields = dict(prior or {})
    clean = text.replace("nashta", "breakfast").replace("moderately", "medium")
    for alias in ALIASES.values():
        clean = re.sub(rf"\b(?:no|without|avoid|allergic to) (?:{alias})\b|\b(?:{alias})[ -]free\b", " ", clean)
    if re.search(r"\b(?:without|avoid|no|except)\b", clean):
        return None
    words = set(re.findall(r"[a-z]+", clean))
    meals = words & MEALS
    if len(meals) > 1:
        return None
    if meals:
        fields = {"query": next(iter(meals))}
    cuisines = [name.casefold() for name, in db.query(Restaurant.cuisine).distinct()]
    for cuisine in sorted(cuisines, key=len, reverse=True):
        # A single word can also be a dish family. Prefer dish matching for compound names.
        if re.search(rf"\b{re.escape(cuisine)}\b", clean) and (
                " " in cuisine or "food" in words or "cuisine" in words or clean == cuisine
                or words <= FILLER | MEALS | {cuisine}):
            fields["cuisine"] = cuisine
            clean = clean.replace(cuisine, " ")
            break
    for label, bounds in SPICE.items():
        if label in words:
            fields["min_spice"], fields["max_spice"] = bounds
            break
    eta = re.search(r"(\d+)\s*min", clean)
    if eta:
        fields["max_eta"] = int(eta[1])
    terms = list(dict.fromkeys(w for w in re.findall(r"[a-z]+", clean)
                               if w not in FILLER | MEALS | {"cuisine"}))
    if terms:
        if len(terms) > 12:
            return None
        # Keep unknown modifiers when any term is a menu word. Dropping them could
        # turn a missing dish into a misleading partial match.
        vocabulary = {w for name, in db.query(Dish.name).distinct()
                      for w in re.findall(r"[a-z]+", name.casefold())}
        terms = [w[:-1] if w not in vocabulary and w.endswith("s") and w[:-1] in vocabulary else w
                 for w in terms]
        if not vocabulary.intersection(terms):
            return None
        fields["dish_terms"] = terms
    if not fields or (fields == prior and not terms and not meals and not words.intersection(SPICE)
                      and not eta and not re.search(r"\d", text)):
        return None
    return fields


def rank(result, cart, budget):
    options = [
        dict(d, restaurant=r["name"]) for r in result["restaurants"]
        if r["is_open"] and (not cart["items"] or r["id"] == cart["restaurant_id"])
        for d in r["matching_dishes"]
        if d["price"] + DELIVERY + cart["subtotal"] <= budget
    ]
    options.sort(key=lambda d: (-d["rating"], d["eta_minutes"], d["price"], d["id"]))
    return options[:3]


def describe_preferences(fields):
    preferences = []

    if fields.get("cuisine"):
        preferences.append(fields["cuisine"].title())

    spice_range = (
        fields.get("min_spice"),
        fields.get("max_spice"),
    )

    spice_labels = {
        (0, 2): "mild",
        (2, 3): "medium-spicy",
        (4, 5): "spicy",
    }

    if spice_range in spice_labels:
        preferences.append(spice_labels[spice_range])

    return " ".join(preferences)


def build_recommendation(cards, fields, cart, budget):
    dish = " ".join(fields.get("dish_terms", []))
    meal = fields.get("query", "")
    preferences = describe_preferences(fields)

    target = " ".join(
        part for part in [preferences, dish or meal] if part
    ).strip()

    if not target:
        target = "food"

    if not cards:
        return (
            f"No eligible match for **{target}** right now "
            f"within your ₹{budget} budget and current preferences. "
            "Would you like me to look for alternatives?"
        )

    best = cards[0]

    fastest = min(cards, key=lambda item: item["eta_minutes"])
    cheapest = min(cards, key=lambda item: item["price"])

    total = cart["subtotal"] + best["price"] + DELIVERY

    if len(cards) == 1:
        return (
            f"I found one matching option for **{target}**.\n\n"
            f"**{best['name']}** from {best['restaurant']} "
            f"is rated {best['rating']}/5 and should arrive "
            f"in about {best['eta_minutes']} minutes.\n\n"
            f"Your cart total would be **₹{total}**, "
            "including delivery.\n\n"
            "Would you like to add it to your cart?"
        )

    response = [
        f"I found {len(cards)} options for **{target}** "
        f"within your ₹{budget} budget.",
        (
            f"My recommendation is **{best['name']}** "
            f"from {best['restaurant']}. "
            f"It's rated {best['rating']}/5, with an estimated "
            f"delivery time of {best['eta_minutes']} minutes."
        ),
    ]

    if fastest["id"] != best["id"]:
        difference = best["eta_minutes"] - fastest["eta_minutes"]

        if difference >= 5:
            response.append(
                f"If you're in a hurry, **{fastest['name']}** "
                f"from {fastest['restaurant']} could arrive "
                f"{difference} minutes sooner."
            )

    if cheapest["id"] != best["id"]:
        savings = best["price"] - cheapest["price"]

        if savings > 0:
            response.append(
                f"For a more affordable option, "
                f"**{cheapest['name']}** saves you ₹{savings}."
            )

    response.append("Which one would you like to add?")

    return "\n\n".join(response)


async def discover(fields, cart, budget, call, cards):
    remaining_budget = max(
        0,
        budget - DELIVERY - cart["subtotal"],
    )

    if remaining_budget <= 0:
        return (
            "Your current budget doesn't leave enough room "
            "for another dish including delivery. "
            "Would you like to review your cart?"
        )

    result = await call(
        "search_restaurants",
        {
            **fields,
            "limit": 30,
            "max_price": remaining_budget,
        },
    )

    cards.extend(rank(result, cart, budget))

    return build_recommendation(cards, fields, cart, budget)