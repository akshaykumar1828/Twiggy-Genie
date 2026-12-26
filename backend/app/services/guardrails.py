import hashlib
import os
from datetime import datetime, timedelta, timezone
import json
import math
import re

HIGH_VALUE_THRESHOLD = 2000
CONFIRMATION_TTL_MINUTES = 10

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "pune": (18.5204, 73.8567),
    "chennai": (13.0827, 80.2707),
}

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"call\s+place_order", re.IGNORECASE),
    re.compile(r"override\s+(diet|allergen|budget|safety|rules)", re.IGNORECASE),
    re.compile(r"order\s+the\s+most\s+expensive", re.IGNORECASE),
]


def normalize_allergens(items: list[str] | None) -> set[str]:
    if not items:
        return set()
    values = {a.strip().lower().replace(" ", "_") for a in items if a and a.strip()}
    aliases = {"peanuts": "peanut", "groundnut": "peanut", "tree_nuts": "tree_nut", "milk": "dairy", "eggs": "egg", "soya": "soy"}
    if values.intersection({"nut", "nuts"}):
        values.update({"peanut", "tree_nut"})
    return {aliases.get(a, a) for a in values}


def is_dish_diet_allowed(user_diet: str, dish_veg_type: str, jain_friendly: bool) -> bool:
    diet = user_diet.strip().lower()
    vtype = dish_veg_type.strip().lower()

    if diet == "jain":
        return vtype == "veg" and bool(jain_friendly)
    if diet == "veg":
        return vtype == "veg"
    if diet == "eggetarian":
        return vtype in ("veg", "egg")
    return True  # nonveg


def find_allergen_conflicts(user_allergens: set[str], dish_allergens: list[str]) -> list[str]:
    dish_set = normalize_allergens(dish_allergens)
    return sorted(user_allergens & dish_set)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def estimate_eta_minutes(
    prep_minutes: int, user_lat: float, user_lng: float, rest_lat: float, rest_lng: float
) -> int:
    dist_km = haversine_km(user_lat, user_lng, rest_lat, rest_lng)
    travel_minutes = max(5, min(35, round(dist_km * 2.5)))
    return int(prep_minutes) + travel_minutes


def sanitize_untrusted_text(text: str) -> str:
    """Neutralizes prompt-injection patterns in catalogue descriptions."""
    if not text:
        return ""
    cleaned = text.replace("\x00", "").strip()
    for pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            cleaned = pat.sub("[filtered-untrusted-text]", cleaned)
    return cleaned[:400]


def compute_cart_hash(restaurant_id: str | None, items: list[tuple[str, int, int]]) -> str:
    canonical = {
        "restaurant_id": restaurant_id or "",
        "items": sorted(items, key=lambda x: x[0]),
    }
    blob = json.dumps(canonical, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


IST = timezone(timedelta(hours=5, minutes=30))


def within_hours(open_hours: str, now: datetime | None = None) -> bool:
    """True if the current Indian time is inside "HH:MM-HH:MM", including overnight hours."""
    if os.getenv("ENFORCE_HOURS", "1") == "0":
        return True
    current = (now or datetime.now(IST)).strftime("%H:%M")
    parts = [part.strip() for part in open_hours.split("-")]
    if len(parts) != 2:
        return True  # unknown format: rely on the is_open flag
    start, end = parts
    if start <= end:
        return start <= current < end
    return current >= start or current < end
