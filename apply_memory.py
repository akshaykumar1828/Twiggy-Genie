"""Run once from the project root, after apply_patch.py: python apply_memory.py"""
from pathlib import Path

AGENT = Path("genie/agent.py")
CONSTRAINTS = Path("backend/app/services/constraints.py")


def load(path):
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def sub(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"Could not find exactly one:\n{old}\nNothing changed.")
    return text.replace(old, new)


agent, limits = load(AGENT), load(CONSTRAINTS)
if 'context["saved_request"]' in agent:
    raise SystemExit("Already applied. Nothing changed.")

# agent.py: give the model the saved sentence, then store the new one.
agent = sub(agent, '        memory = db.get(CheckoutState, uid).constraints.get("menu") if history else None\n',
            '        memory = db.get(CheckoutState, uid).constraints.get("menu") if history else None\n'
            '        saved = db.get(CheckoutState, uid).constraints.get("request") if history else None\n')
agent = sub(agent, "    try:\n        plan = await understand(",
            '    context["saved_request"] = saved\n    try:\n        plan = await understand(')
agent = sub(agent, "if cards else None)\n        return answer",
            "if cards else None,\n                          request=plan.request or None)\n        return answer")
if "answer = plan.reply or answer" not in agent:
    summary = '        summary = "; ".join(f"{i}. {d[\'name\']} at {d[\'restaurant\']}"\n                            for'
    agent = sub(agent, summary, "        answer = plan.reply or answer\n" + summary)

# constraints.py: store the sentence, and stop chat words locking budget or veg.
limits = sub(limits, "def save_dialogue(db, uid, message, answer, search=None, *, menu=None):",
             "def save_dialogue(db, uid, message, answer, search=None, *, menu=None, request=None):")
limits = sub(limits, "        state.constraints = dict(state.constraints, menu=menu if",
             '        previous_request = state.constraints.get("request") if len(turns) > 1 else None\n'
             "        state.constraints = dict(state.constraints, request=request or previous_request,\n"
             "                                 menu=menu if")
limits = sub(limits, '("dialogue", "last_turn", "search", "menu")',
             '("dialogue", "last_turn", "search", "menu", "request")')
limits = sub(limits, 'return (min(user.default_budget, temp.get("budget", user.default_budget)),\n'
             '            max(user.diet, temp.get("diet", "nonveg"), key=DIETS.index),',
             '# Chat budget and veg wishes live in the saved request. Jain stays strict.\n'
             '    strict = "jain" if temp.get("diet") == "jain" else "nonveg"\n'
             '    return (user.default_budget,\n'
             '            max(user.diet, strict, key=DIETS.index),')

for path, text in ((AGENT, agent), (CONSTRAINTS, limits)):
    compile(text, str(path), "exec")
for path, text in ((AGENT, agent), (CONSTRAINTS, limits)):
    raw = path.read_bytes()
    path.with_suffix(".py.bak2").write_bytes(raw)
    if b"\r\n" in raw:
        text = text.replace("\n", "\r\n")
    path.write_bytes(text.encode("utf-8"))
print("Updated agent.py and constraints.py (backups end in .bak2)")