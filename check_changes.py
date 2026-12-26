"""Read-only: which changes are in your files? Run from the project root: python check_changes.py"""
from pathlib import Path

SHOP = "backend/app/services/commerce.py"
APP = "frontend/src/App.tsx"
CHECKS = [  # (feature, file, text that shows it is there, what to run if missing)
    ("LLM understanding in chat", "genie/agent.py", "from genie.understand import", "apply_patch.py"),
    ("Remembers your request", "genie/agent.py", 'context["saved_request"]', "apply_memory.py"),
    ("Sees dishes on screen", "genie/agent.py", 'context["displayed"]', "chat_patch.py"),
    ("Latest understand.py", "genie/understand.py", "the user cannot see the other candidates", "copy understand.py"),
    ("Chat budget enforced", "backend/app/services/constraints.py", '"request", "budget"', "fix_budget.py"),
    ("Opening hours", "backend/app/services/guardrails.py", "def within_hours", "add_hours.py"),
    ("Opening-hours format fix", "backend/app/services/guardrails.py", "len(parts) != 2", "fix_hours.py"),
    ("Distance in cart", SHOP, '"distance_km"', "cart_patch.py"),
    ("Bill layout", APP, "Bill Details", "bill_patch.py"),
    ("Browse open/closed", SHOP, '"open_now"', "browse_patch.py"),
    ("Sort by button", APP, "setSortOpen", "sort_button.py"),
    ("Compact sort options", APP, "accentColor: '#9c2f1b'", "fix_sort_style.py"),
    ("Order again card", APP, "Order again", "reorder_patch.py"),
    ("Address lookup", "backend/app/services/geocode.py", "def geocode", "copy geocode.py"),
]

for feature, name, marker, fix in CHECKS:
    path = Path(name)
    found = path.exists() and marker in path.read_text(encoding="utf-8", errors="replace")
    print(f"{'OK     ' if found else 'MISSING'} {feature:28}" + ("" if found else f" -> {fix}"))