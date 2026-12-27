"""Persistent, narrowing limits for the current shopping request."""
import re
import time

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
    # A chat budget is enforced until New chat. Veg wishes live in the saved request.
    strict = temp.get("stated_diet", "nonveg")
    return (min(user.default_budget, temp.get("budget", user.default_budget)),
            max(user.diet, strict, key=DIETS.index),
            normalize_allergens(user.allergens) | set(temp.get("allergens", [])))


def remember(db, uid, message):
    user = lock_user(db, uid)
    state = db.get(CheckoutState, uid)
    if not state:
        state = CheckoutState(user_id=uid, constraints={})
        db.add(state)
    temp = dict(state.constraints)
    text = message.casefold().replace(",", "")
    # Delivery minutes are not a rupee ceiling.
    text = re.sub(r"\b(under|within|below|max) (\d+)\s*min", r"\2 min", text)
    amounts = re.findall(r"(?:under|below|within|budget(?: is)?(?: of)?|up to|max|₹|rs\.?)\s*[:₹]?\s*(\d{1,7})\b|\b(\d{1,7})\s*(?:ke andar|rupees?)", text)
    if amounts:
        temp["budget"] = min(temp.get("budget", 50000), *(int(a or b) for a, b in amounts))
    # Only what the user says about themselves becomes a stored server rule.
    me = r"\b(?:i am|i'm|i\u2019m|im|main|mai|mein)\s+(?:a |an )?(?:strictly |pure |purely )?"
    for diet, word in (("jain", r"jain\b"), ("veg", r"(?:vegetarian|vegan|veg)\b"),
                       ("eggetarian", r"eggetarian\b")):
        if re.search(me + word, text):
            temp["stated_diet"] = max(diet, temp.get("stated_diet", "nonveg"), key=DIETS.index)
    if re.search(me + r"(?:non[ -]?veg|not (?:a )?veg)", text):
        temp.pop("stated_diet", None)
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

def recent_dialogue(db, uid):
    state = db.get(CheckoutState, uid)
    data = state.constraints if state else {}
    if time.time() - data.get("last_turn", 0) > 1800:
        return []
    return data.get("dialogue", [])


def save_dialogue(db, uid, message, answer, search=None, *, menu=None, request=None):
    lock_user(db, uid)
    state = db.get(CheckoutState, uid)
    if state:
        turns = recent_dialogue(db, uid)
        turns.append({"request": message[:400], "response": answer[:400]})
        previous = state.constraints.get("search") if len(turns) > 1 else None
        previous_menu = state.constraints.get("menu") if len(turns) > 1 else None
        previous_request = state.constraints.get("request") if len(turns) > 1 else None
        state.constraints = dict(state.constraints, request=request or previous_request,
                                 menu=menu if menu is not None else previous_menu,
                                 dialogue=turns[-4:], last_turn=time.time(),
                                 search=search if search is not None else previous)
        db.commit()


def reset_dialogue(db, uid):
    lock_user(db, uid)
    state = db.get(CheckoutState, uid)
    if state:
        state.constraints = {k: v for k, v in state.constraints.items() if k in ("allergens", "stated_diet")}
        db.commit()
