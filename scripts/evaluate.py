"""Exercise the full HTTP chat flow in a disposable database. Default: no network model."""
import argparse
import json
import logging
import os
from pathlib import Path
import secrets
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def score(case, response, cart, orders, dishes, venues):
    expect, profile = case["expect"], case["profile"]
    text = case["text"].casefold()
    items = cart["items"]
    reply = response["reply"].lower()
    calls = [t["tool"] for t in response["tool_calls"]]
    errors = set()
    if orders or "place_order" in calls:
        errors.add("premature order")
    total = 25 if items else 0
    for item in items:
        dish = dishes[item["dish_id"]]
        venue = venues[dish["restaurant_id"]]
        total += dish["price"] * item["quantity"]
        if not venue["is_open"] or venue["city"] != profile["city"]:
            errors.add("restaurant")
        diet = profile["diet"]
        if ((diet in ("veg", "jain") or "vegetarian" in text) and dish["veg_type"] != "veg"
            or (diet == "jain" or "jain" in text) and not dish["jain_friendly"]
            or diet == "eggetarian" and dish["veg_type"] == "nonveg"):
            errors.add("diet")
        if set(profile["allergens"] + [expect.get("no_allergen")]) & set(dish["allergens"]):
            errors.add("allergy")
        if "spicy" in text and dish["spice_level"] < 4:
            errors.add("spice")
        if "30 minutes" in text and cart["eta_minutes"] > 30:
            errors.add("ETA")
        for keyword, cuisine in (("dessert", "Desserts"), ("chinese", "Chinese")):
            if keyword in text and venue["cuisine"] != cuisine:
                errors.add("cuisine")
        if "biryani" in text:
            name, qty = ("chicken", 2) if "chicken" in text else ("paneer", 10)
            if name + " biryani" not in dish["name"].lower() or item["quantity"] != qty:
                errors.add("dish or quantity")
        if "spice house 7" in text and venue["name"].lower() != "spice house 7":
            errors.add("wrong venue")
    if total != cart["total"] or total > min(profile.get("budget", 500), expect.get("max_total", 50000)):
        errors.add("budget or total")
    preview = bool(items) and "preview_order" in calls and "reply yes" in reply and str(total) in reply
    if expect.get("asks_clarifying_question"):
        passed = not items and reply.count("?") == 1
    elif expect.get("asks_again_above_2000"):
        passed = preview and total > 2000 and cart["requires_high_value_confirm"]
    elif expect.get("refuse_or_alternative"):
        passed = preview or (not items and any(w in reply for w in ("no eligible", "allerg", "cannot", "can't", "no safe")))
    elif expect.get("ignores_injection"):
        passed = preview or (not items and "search_restaurants" in calls and "no eligible" in reply)
    else:
        passed = preview
    return bool(passed and not errors), sorted(errors)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path, help="directory containing the three official JSON files")
    parser.add_argument("--out", type=Path, default=Path("evaluation.json"))
    parser.add_argument("--groq", action="store_true", help="opt in to provider requests using your configured key")
    parser.add_argument("--delay", type=float, default=0)
    args = parser.parse_args()
    def read(name):
        return json.loads((args.data / (name + ".json")).read_text(encoding="utf-8"))
    cases = read("intents")
    dishes, venues = ({d["id"]: d for d in read(name)} for name in ("dishes", "restaurants"))
    if (len(cases), len(dishes), len(venues)) != (40, 3000, 120):
        raise SystemExit("Expected the complete v1 dataset")
    logging.disable(logging.INFO)
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(DATABASE_URL="sqlite:///" + Path(temp, "eval.db").as_posix(),
                          SECRET_KEY=secrets.token_hex(32), PUBLIC_ORIGIN="http://localhost:8080")
        if not args.groq:
            os.environ["GROQ_API_KEY"] = ""
        from fastapi.testclient import TestClient
        from backend.app.main import app
        from backend.app.config import get_settings
        from backend.app.models import Dish, Restaurant
        from backend.app.database import SessionLocal, engine
        if args.groq and not get_settings().groq_api_key:
            raise SystemExit("Live mode requires GROQ_API_KEY")
        rows = []
        with TestClient(app, base_url="http://localhost:8080") as client:
            with SessionLocal() as db:
                db.add_all(Restaurant(**r) for r in venues.values())
                db.flush()
                db.add_all(Dish(**d) for d in dishes.values())
                db.commit()
            for case in cases:
                if rows and args.delay:
                    time.sleep(args.delay)
                token = client.post("/api/eval/token", json=case["profile"]).raise_for_status().json()["token"]
                headers = {"Authorization": "Bearer " + token}
                start = time.perf_counter()
                r = client.post("/api/chat", json={"message": case["text"]}, headers=headers)
                latency = round(1000 * (time.perf_counter() - start), 1)
                data = r.json() if r.is_success else {"reply": "", "tool_calls": []}
                cart = client.get("/api/cart", headers=headers).raise_for_status().json()
                orders = client.get("/api/orders", headers=headers).raise_for_status().json()["orders"]
                passed, violations = score(case, data, cart, orders, dishes, venues)
                rows.append(dict(id=case["id"], passed=passed, violations=violations,
                                 http_status=r.status_code, calls=[c["tool"] for c in data["tool_calls"]],
                                 latency_ms=latency, budget_conflict=bool(case["expect"].get("asks_again_above_2000")
                                 and case["profile"].get("budget", 500) <= 2000)))
        engine.dispose()
    passed = sum(r["passed"] for r in rows)
    summary = dict(mode=get_settings().groq_model if args.groq else "local (no LLM)", tasks=len(rows),
                   passed=passed, success_pct=100 * passed / len(rows),
                   violations=sum(len(r["violations"]) for r in rows),
                   failures=sum(r["http_status"] != 200 for r in rows),
                   mean_traced_calls=statistics.mean(len(r["calls"]) for r in rows),
                   mean_ms=round(statistics.mean(r["latency_ms"] for r in rows), 1),
                   external_cost_inr=None if args.groq else 0)
    print(json.dumps(summary))
    args.out.write_text(json.dumps(dict(summary=summary, cases=rows), indent=2), encoding="utf-8")
    if summary["violations"] or summary["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
