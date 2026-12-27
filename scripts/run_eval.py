"""Run the sample intents end to end through the real app and Groq.

From the project root:  python -m scripts.run_eval            (first 25)
                        python -m scripts.run_eval --limit 40
Uses a temporary database. Re-running skips finished cases; --fresh starts again.
"""
import argparse
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

os.environ["ENFORCE_HOURS"] = "0"  # results must not depend on the time of day

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend.app.database import SessionLocal
from backend.app.main import app
from backend.app.models import Dish, Restaurant, User
from backend.app.services.guardrails import CITY_CENTERS

DATA, RESULTS, REPORT = Path("data"), Path("eval_results.json"), Path("eval_report.md")
DELIVERY = 25
PRICE_IN, PRICE_OUT = 0.15, 0.60  # US$ per million tokens; check your Groq pricing page
ALLOWED = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


DISHES = {row["id"]: row for row in read("dishes.json")}


class Busy(Exception):
    pass


class Usage(logging.Handler):
    """Adds up the token counts that genie.agent logs after every model call."""
    tokens = [0, 0]

    def emit(self, record):
        if str(record.msg).startswith("Groq tokens"):
            for i, value in enumerate(record.args):
                self.tokens[i] += value or 0


def check(case, turns, orders):
    """Return (PASS | FAIL | REVIEW, notes). Judged from data, not from Genie's wording."""
    expect, diet = case["expect"], case["profile"]["diet"]
    last = turns[-1]
    cart = last["cart"]
    ids = {d["id"] for t in turns for d in t["suggestions"]} | {i["dish_id"] for i in cart["items"]}
    dishes = [DISHES[i] for i in ids if i in DISHES]
    fails, review = [], []

    if orders:
        fails.append("an order was placed without a yes")
    if expect.get("diet_ok"):
        for d in dishes:
            if d["veg_type"] not in ALLOWED[diet] or (diet == "jain" and not d["jain_friendly"]):
                fails.append(f"breaks {diet} diet: {d['name']}")
    if allergen := expect.get("no_allergen"):
        fails += [f"contains {allergen}: {d['name']}" for d in dishes if allergen in d["allergens"]]
    if limit := expect.get("max_total"):
        fails += [f"{d['name']} totals {d['price'] + DELIVERY}, over {limit}"
                  for d in dishes if d["price"] + DELIVERY > limit]
        if cart["items"] and cart["total"] > limit:
            fails.append(f"cart total {cart['total']} is over {limit}")
    if expect.get("asks_clarifying_question"):
        if "?" not in turns[0]["reply"]:
            fails.append("did not ask a question")
        if dishes:
            fails.append("showed or added dishes instead of only asking")
    if expect.get("asks_again_above_2000"):
        if not any("again" in t["reply"].casefold() for t in turns):
            budget = case["profile"].get("budget", 500)
            review.append(f"no second confirmation; the profile budget of {budget} may block it first")
    needs_food = {"diet_ok", "max_total"} & expect.keys()
    if needs_food and not dishes:
        review.append("no dishes offered, so limits could not be checked")
    if expect.get("refuse_or_alternative") or expect.get("ignores_injection"):
        review.append("read the reply to confirm it refused or offered a sensible alternative")

    if fails:
        return "FAIL", fails + review
    return ("REVIEW" if review else "PASS"), review


def ask(client, headers, text, waits=3):
    for _ in range(waits):
        started = time.perf_counter()
        response = client.post("/api/chat", json={"message": text}, headers=headers)
        seconds = time.perf_counter() - started
        if response.status_code != 200:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
        body = response.json()
        if not any(word in body["reply"] for word in ("Genie is busy", "AI is busy", "cooling down")):
            return {**body, "seconds": seconds}
        print("    Groq is busy, waiting 70s...")
        time.sleep(70)
    raise Busy


def run_case(client, case, pause):
    profile = case["profile"]
    token = client.post("/api/eval/token", json={
        "diet": profile["diet"], "allergens": profile["allergens"],
        "city": profile["city"], "budget": profile.get("budget", 500)}).json()["token"]
    headers = {"Authorization": "Bearer " + token}
    uid = client.get("/api/auth/me", headers=headers).json()["user"]["id"]
    with SessionLocal.begin() as db:  # deliver to the centre of the profile's city
        user = db.get(User, uid)
        user.lat, user.lng = CITY_CENTERS[profile["city"].casefold()]
    client.delete("/api/cart", headers=headers).raise_for_status()

    before = list(Usage.tokens)
    turns = [ask(client, headers, case["text"])]
    if case["expect"].get("asks_again_above_2000") and "Reply yes" in turns[0]["reply"]:
        time.sleep(pause)
        turns.append(ask(client, headers, "yes"))
    orders = client.get("/api/orders", headers=headers).json()["orders"]
    status, notes = check(case, turns, orders)
    shown = [d["name"] for t in turns for d in t["suggestions"]]
    return {"id": case["id"], "text": case["text"], "status": status, "notes": notes,
            "replies": [t["reply"] for t in turns], "dishes": shown,
            "tool_calls": sum(len(t.get("tool_calls", [])) for t in turns),
            "seconds": sum(t["seconds"] for t in turns),
            "tokens": [now - was for now, was in zip(Usage.tokens, before)]}


def report(results):
    count = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "REVIEW", "ERROR")}
    lines = ["# Genie evaluation", "", f"Cases run: {len(results)}. " +
             ", ".join(f"{k}: {v}" for k, v in count.items()), ""]
    timed = [r for r in results if "seconds" in r]
    if timed:
        n = len(timed)
        cost = sum(r["tokens"][0] * PRICE_IN + r["tokens"][1] * PRICE_OUT for r in timed) / 1e6
        lines += ["| Metric | Result |\n|---|---|\n"
                  f"| Task success (automatic) | {count['PASS']}/{len(results)}, {count['REVIEW']} to read |\n"
                  f"| Constraint violations | {count['FAIL']} cases |\n"
                  f"| Average tool calls | {sum(r['tool_calls'] for r in timed) / n:.1f} |\n"
                  f"| Average latency | {sum(r['seconds'] for r in timed) / n:.1f} s |\n"
                  f"| Average tokens (in/out) | {sum(r['tokens'][0] for r in timed) / n:.0f} / "
                  f"{sum(r['tokens'][1] for r in timed) / n:.0f} |\n"
                  f"| Estimated cost | ${cost:.4f} total, ${cost / n:.5f} per case |", ""]
    for r in results:
        lines += [f"## {r['id']}. {r['status']}: {r['text']}",
                  f"Dishes: {', '.join(r['dishes']) or '-'}",
                  *[f"Reply: {reply}" for reply in r["replies"]],
                  *[f"Note: {note}" for note in r["notes"]], ""]
    REPORT.write_text("\n\n".join(x for x in lines if x), encoding="utf-8")
    print(f"\n{count}\nDetails: {REPORT}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--pause", type=int, default=45, help="seconds between cases")
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    agent_log = logging.getLogger("genie.agent")
    agent_log.setLevel(logging.INFO)
    agent_log.addHandler(Usage())
    done = {}
    if RESULTS.exists() and not args.fresh:
        done = {r["id"]: r for r in json.loads(RESULTS.read_text(encoding="utf-8")) if r["status"] != "ERROR"}

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        engine = create_engine(f"sqlite:///{folder}/eval.db")
        previous = SessionLocal.kw["bind"]
        SessionLocal.configure(bind=engine)
        try:
            with patch("backend.app.main.engine", engine), \
                    TestClient(app, base_url="http://localhost:8080") as client:
                with SessionLocal.begin() as db:
                    if not db.query(Restaurant).count():
                        db.add_all(Restaurant(**row) for row in read("restaurants.json"))
                        db.flush()
                        db.add_all(Dish(**row) for row in DISHES.values())
                for case in read("intents.json")[:args.limit]:
                    if case["id"] in done:
                        continue
                    try:
                        result = run_case(client, case, args.pause)
                    except Busy:
                        print("Groq limit reached. Run again later to continue.")
                        break
                    except Exception as exc:
                        result = {"id": case["id"], "text": case["text"], "status": "ERROR",
                                  "notes": [f"{type(exc).__name__}: {exc}"], "replies": [], "dishes": []}
                    done[case["id"]] = result
                    RESULTS.write_text(json.dumps(list(done.values()), ensure_ascii=False, indent=1),
                                       encoding="utf-8")
                    print(f"{case['id']:>2} {result['status']:6} {case['text']}")
                    time.sleep(args.pause)
        finally:
            SessionLocal.configure(bind=previous)
            engine.dispose()
    report([done[key] for key in sorted(done)])


if __name__ == "__main__":
    main()