"""Run once from the project root: python fix_budget.py"""
from pathlib import Path

PATH = Path("backend/app/services/constraints.py")
CHANGES = [
    ("# Chat budget and veg wishes live in the saved request. Jain stays strict.",
     "# A chat budget is enforced until New chat. Veg wishes live in the saved request."),
    ("return (user.default_budget,",
     'return (min(user.default_budget, temp.get("budget", user.default_budget)),'),
    ('("dialogue", "last_turn", "search", "menu", "request")',
     '("dialogue", "last_turn", "search", "menu", "request", "budget")'),
]

text = PATH.read_bytes().decode("utf-8")
for old, new in CHANGES:
    if text.count(old) != 1:
        raise SystemExit(f"Could not find exactly one: {old}\nNothing changed.")
    text = text.replace(old, new)
compile(text, str(PATH), "exec")
PATH.write_bytes(text.encode("utf-8"))
print("Fixed constraints.py")