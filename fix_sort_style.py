"""Make the sort options compact. Run after sort_button.py: python fix_sort_style.py"""
from pathlib import Path

APP = Path("frontend/src/App.tsx")
CHANGES = [
    ('<input type="radio" name="sort" checked={sortBy === value}',
     '<input type="radio" name="sort" checked={sortBy === value}\n'
     "                            style={{ width: 16, height: 16, minWidth: 16, margin: 0, padding: 0, flex: 'none', accentColor: '#9c2f1b' }}"),
    ("<label key={value} style={{ display: 'flex', gap: 10, padding: '10px 8px', cursor: 'pointer', color: '#2b2420' }}>",
     "<label key={value} style={{ display: 'flex', alignItems: 'center', gap: 10, margin: 0, padding: '9px 8px',\n"
     "                          fontSize: 14, fontWeight: 500, whiteSpace: 'nowrap', cursor: 'pointer', color: '#2b2420' }}>"),
]

raw = APP.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if "accentColor: '#9c2f1b'" in text:
    raise SystemExit("Already applied. Nothing changed.")
for old, new in CHANGES:
    if text.count(old) != 1:
        raise SystemExit("Sort button not found. Nothing changed.")
    text = text.replace(old, new)
if "\r\n" in raw:
    text = text.replace("\n", "\r\n")
APP.write_bytes(text.encode("utf-8"))
print("Sort options are now compact")