"""Run once from the project root: python add_hours.py"""
from pathlib import Path

GUARD = Path("backend/app/services/guardrails.py")
SHOP = Path("backend/app/services/commerce.py")

HOURS = '''

IST = timezone(timedelta(hours=5, minutes=30))


def within_hours(open_hours: str, now: datetime | None = None) -> bool:
    """True if the current Indian time is inside "HH:MM-HH:MM", including overnight hours."""
    if os.getenv("ENFORCE_HOURS", "1") == "0":
        return True
    current = (now or datetime.now(IST)).strftime("%H:%M")
    start, end = (part.strip() for part in open_hours.split("-"))
    if start <= end:
        return start <= current < end
    return current >= start or current < end
'''


def load(path):
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def sub(text, old, new, count=1):
    if text.count(old) != count:
        raise SystemExit(f"Expected {count} of:\n{old}\nNothing changed.")
    return text.replace(old, new)


guard, shop = load(GUARD), load(SHOP)
if "def within_hours" in guard:
    raise SystemExit("Already added. Nothing changed.")
guard = sub(guard, "import hashlib\n", "import hashlib\nimport os\nfrom datetime import datetime, timedelta, timezone\n")
guard = guard.rstrip("\n") + "\n" + HOURS
shop = sub(shop, "    normalize_allergens,\n)", "    normalize_allergens,\n    within_hours,\n)")
line = "    restaurants = q.order_by(Restaurant.rating.desc()).all()\n"
shop = sub(shop, line, line + "    if open_only:\n        restaurants = [r for r in restaurants if within_hours(r.open_hours)]\n")
shop = sub(shop, "if not rest or not rest.is_open:\n",
           "if not rest or not rest.is_open or not within_hours(rest.open_hours):\n", 3)

for path, text in ((GUARD, guard), (SHOP, shop)):
    compile(text, str(path), "exec")
for path, text in ((GUARD, guard), (SHOP, shop)):
    raw = path.read_bytes()
    path.with_suffix(".py.bak").write_bytes(raw)
    if b"\r\n" in raw:
        text = text.replace("\n", "\r\n")
    path.write_bytes(text.encode("utf-8"))
print("Added opening-hours checks")