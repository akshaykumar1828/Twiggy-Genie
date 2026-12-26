"""Run once from the project root, after add_hours.py: python fix_hours.py"""
from pathlib import Path

PATH = Path("backend/app/services/guardrails.py")
OLD = 'start, end = (part.strip() for part in open_hours.split("-"))'
NEW = ('parts = [part.strip() for part in open_hours.split("-")]\n'
       '    if len(parts) != 2:\n'
       '        return True  # unknown format: rely on the is_open flag\n'
       '    start, end = parts')

text = PATH.read_bytes().decode("utf-8")
if text.count(OLD) != 1:
    raise SystemExit("Line not found. Nothing changed.")
if "\r\n" in text:
    NEW = NEW.replace("\n", "\r\n")
text = text.replace(OLD, NEW)
compile(text, str(PATH), "exec")
PATH.write_bytes(text.encode("utf-8"))
print("Fixed guardrails.py")