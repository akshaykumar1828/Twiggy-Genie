"""Run once from the project root: python apply_patch.py"""
import re
from pathlib import Path

PATH = Path("genie/agent.py")
raw = PATH.read_bytes()
src = raw.decode("utf-8").replace("\r\n", "\n")
if "from genie.understand import" in src:
    raise SystemExit("Already patched. Nothing changed.")

BLOCK = '    with SessionLocal() as db:\n        budget, diet, allergens = remember(db, uid, message)\n        history = recent_dialogue(db, uid)\n        memory = db.get(CheckoutState, uid).constraints.get("menu") if history else None\n    cart = await call("view_cart", {})\n    direct = await edit(text.rstrip(".!"), cart, budget, call, preview)\n    if direct:\n        return direct\n\n    settings = get_settings()\n    if not settings.groq_api_key:\n        return await local_order(text, cart, budget, call, preview)\n    model = ChatGroq(api_key=settings.groq_api_key, model=settings.groq_model,\n                     temperature=0, timeout=15, max_retries=0, max_tokens=2048,\n                     reasoning_effort="low")\n    context = model_context(city, budget, diet, allergens, cart, history, memory)\n    context.pop("filters", None)  # old filters must not stick to a new request\n    try:\n        plan = await understand(model, invoke, message, context, history)\n    except ProviderUnavailable:\n        return "Genie is busy. Please retry shortly or use Browse."\n\n    if plan and plan.action != "other":\n        filters = {}\n        answer = plan.reply or "What would you like to eat?"\n        if plan.action == "recommend" and plan.dishes:\n            seen = memory.get("seen", []) if memory and plan.more else []\n            found, filters = await search(plan, call, city, cart, budget, DELIVERY, seen)\n            cards.extend(found)\n            if not cards:\n                answer = ("Nothing on the menu matches that within your limits right now. "\n                          "Should I change the price, time or dish?")\n        summary = "; ".join(f"{i}. {d[\'name\']} at {d[\'restaurant\']}"\n                            for i, d in enumerate(cards, 1))\n        with SessionLocal() as db:\n            save_dialogue(db, uid, message, summary or answer, filters,\n                          menu=menu_memory(cards, filters, memory if plan.more else None)\n                          if cards else None)\n        return answer\n    browsing = plan is None  # if the plan was unreadable, never edit the cart\n'

def sub(pattern, new, text):
    text, count = re.subn(pattern, lambda m: new, text)
    if count != 1:
        raise SystemExit(f"Expected one match, found {count}: {pattern}\nNothing changed.")
    return text

out = sub(r"(?m)^from genie\.client import connect\n",
          "from genie.client import connect\n"
          "from genie.understand import understand, search, base_name, words\n", src)
out = sub(r"(?ms)^    with SessionLocal\(\) as db:\n        budget, diet, allergens = remember\("
          r".*?^    if not settings\.groq_api_key:\n        return await local_order\([^\n]*\n",
          BLOCK, out)
out = sub(r"model = ChatGroq\([^)]*\)\.bind_tools\(tools\)", "model = model.bind_tools(tools)", out)
out = sub(r'fresh = await call\("search_restaurants", \{\*\*memory\["filters"\], "open_only": True\}\)',
          'fresh = await call("search_restaurants", {\n'
          '        **memory["filters"], "dish_terms": words(base_name(selected["name"])), "open_only": True})', out)

compile(out, str(PATH), "exec")
PATH.with_suffix(".py.bak").write_bytes(raw)
if b"\r\n" in raw:
    out = out.replace("\n", "\r\n")
PATH.write_bytes(out.encode("utf-8"))
print("Patched genie/agent.py (backup: genie/agent.py.bak)")