"""Run once from the project root: python chat_patch.py"""
from pathlib import Path

PATH = Path("genie/agent.py")
OLD = '    context["saved_request"] = saved\n'
NEW = OLD + '''    if memory:  # let the model see the facts of the dishes on screen
        keys = ("name", "restaurant", "price", "eta_minutes", "rating", "spice_level", "allergens")
        context["displayed"] = [dict(position=i, **{k: c.get(k) for k in keys})
                                for i, c in enumerate(memory["cards"], 1)]
'''

raw = PATH.read_bytes()
text = raw.decode("utf-8").replace("\r\n", "\n")
if NEW in text:
    raise SystemExit("Already applied. Nothing changed.")
if text.count(OLD) != 1:
    raise SystemExit("Expected line not found. Nothing changed.")
text = text.replace(OLD, NEW)
compile(text, str(PATH), "exec")
if b"\r\n" in raw:
    text = text.replace("\n", "\r\n")
PATH.write_bytes(text.encode("utf-8"))
print("Updated genie/agent.py")