"""Repair garbled symbols. Run from the project root: python fix_symbols.py"""
from pathlib import Path

# garbled text (UTF-8 once read with the wrong encoding) -> intended character
FIXES = {char.encode("utf-8").decode("cp1252"): char for char in "₹×·’"}

for path in Path("genie").glob("*.py"):
    text = path.read_bytes().decode("utf-8")
    fixed = text
    for bad, good in FIXES.items():
        fixed = fixed.replace(bad, good)
    if fixed != text:
        path.write_bytes(fixed.encode("utf-8"))
        print("Fixed", path)
print("Done")