"""Address to coordinates with OpenStreetMap's Nominatim (free, no key).

Update one saved user:  python -m backend.app.services.geocode demo@gmail.com
Policy: https://operations.osmfoundation.org/policies/nominatim/
"""
import json
import sys
import threading
import time
from functools import lru_cache
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from backend.app.services.guardrails import CITY_CENTERS, haversine_km

URL = "https://nominatim.openstreetmap.org/search?"
AGENT = "TwiggyGenie/1.0 (student project)"  # add your contact email
_lock = threading.Lock()
_last = 0.0


@lru_cache(maxsize=512)
def _lookup(query):
    """One cached request, at most one per second. Network errors are not cached."""
    global _last
    with _lock:
        time.sleep(max(0.0, 1.0 - (time.monotonic() - _last)))
        _last = time.monotonic()
        url = URL + urlencode({"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "in"})
        with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=5) as response:
            rows = json.load(response)
    return (float(rows[0]["lat"]), float(rows[0]["lon"])) if rows else None


def geocode(address, city):
    """Return (lat, lng, source). Only area names are sent, never house or flat numbers."""
    centre = CITY_CENTERS.get(city.strip().casefold())
    areas = [part.strip() for part in address.split(",")
             if part.strip() and not any(ch.isdigit() for ch in part)
             and part.strip().casefold() != city.strip().casefold()]
    for start in range(len(areas)):  # most specific first, then broader
        try:
            found = _lookup(", ".join(areas[start:] + [city]))
        except (OSError, ValueError, KeyError):
            break
        # Reject a match far from the chosen city.
        if found and (not centre or haversine_km(*found, *centre) <= 50):
            return found[0], found[1], "address"
    return (*centre, "city centre") if centre else None


if __name__ == "__main__":
    from backend.app.database import SessionLocal
    from backend.app.models import User

    with SessionLocal.begin() as db:
        user = db.query(User).filter_by(email=sys.argv[1]).one()
        result = geocode(user.address, user.city)
        if result and result[2] == "address":
            user.lat, user.lng = result[0], result[1]
            print(f"Saved {user.lat:.5f}, {user.lng:.5f} for {user.address}")
        else:
            print("Address not found. Nothing changed.")