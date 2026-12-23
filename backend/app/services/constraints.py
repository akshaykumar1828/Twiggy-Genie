"""Persistent, narrowing limits for the current shopping request."""
import re

from backend.app.models import CheckoutState, User
from backend.app.services.guardrails import normalize_allergens

DIETS = ("nonveg", "eggetarian", "veg", "jain")
ALIASES = {
    "peanut": r"peanuts?|groundnuts?|moongphali",
    "tree_nut": r"tree[ _-]?nuts?|cashews?|almonds?|walnuts?",
    "egg": r"eggs?", "dairy": r"dairy|milk", "soy": r"soya?",
    "gluten": r"gluten|wheat", "shellfish": r"shellfish|prawns?|shrimp",
}


def lock_user(db, uid):
    return db.query(User).filter_by(id=uid).populate_existing().with_for_update().one()


def limits(db, user):
    state = db.get(CheckoutState, user.id)
    temp = state.constraints if state else {}
    return (min(user.default_budget, temp.get("budget", user.default_budget)),
            max(user.diet, temp.get("diet", "nonveg"), key=DIETS.index),
            normalize_allergens(user.allergens) | set(temp.get("allergens", [])))


def remember(db, uid, message):
    user = lock_user(db, uid)
    state = db.get(CheckoutState, uid)
    if not state:
        state = CheckoutState(user_id=uid, constraints={})
        db.add(state)
    temp = dict(state.constraints)
    text = message.casefold().replace(",", "")
    amounts = re.findall(r"(?:under|below|within|budget(?: of)?|up to|max|₹|rs\.?)\s*[:₹]?\s*(\d{1,7})\b|\b(\d{1,7})\s*(?:ke andar|rupees?)", text)
    if amounts:
        temp["budget"] = min(temp.get("budget", 50000), *(int(a or b) for a, b in amounts))
    for diet, pattern in (("jain", r"\bjain\b"), ("veg", r"\bveg(?:etarian)?\b"), ("eggetarian", r"\beggetarian\b")):
        if re.search(pattern, re.sub(r"non[ -]?veg(?:etarian)?", "", text)):
            temp["diet"] = max(diet, temp.get("diet", "nonveg"), key=DIETS.index)
    blocked = set(temp.get("allergens", []))
    for name, pattern in ALIASES.items():
        if re.search(rf"\b(?:no|without|exclude|avoid|allerg\w*|free of)\b.{{0,45}}?\b(?:{pattern})\b|\b(?:{pattern})\b[ -]*(?:free|allerg\w*|nahi)", text):
            blocked.add(name)
    if re.search(r"\b(?:no|without|avoid|allergic to) nuts?\b", text):
        blocked.update(("tree_nut", "peanut"))
    temp["allergens"] = sorted(blocked)
    state.constraints = temp
    db.flush()
    result = limits(db, user)
    db.commit()
    return result
