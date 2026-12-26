"""Remove one-time scripts and backups.

python clean_project.py            lists what would be removed
python clean_project.py --delete   removes it (this script too)
"""
import os
import shutil
import sys
from pathlib import Path

ONE_TIME = [
    "apply_patch.py", "apply_memory.py", "fix_budget.py", "add_hours.py", "fix_hours.py",
    "chat_patch.py", "fix_symbols.py", "cart_patch.py", "bill_patch.py", "browse_patch.py",
    "sort_button.py", "fix_sort_style.py", "reorder_patch.py", "check_changes.py",
    "check_db.py", "test_chat.py", "genie/agent_changes.py",
    "eval_report_before.md", "eval_results.json",
]
SKIP = {".git", ".venv", "venv", "node_modules"}
IGNORE = [".env", "*.sqlite3", "*.bak", "*.bak2", "__pycache__/", ".venv/",
          "node_modules/", "dist/", ".pytest_cache/", "eval_results.json"]

delete = "--delete" in sys.argv
targets = [Path(name) for name in ONE_TIME if Path(name).is_file()]
folders = []
for root, dirs, files in os.walk("."):
    dirs[:] = [d for d in dirs if d not in SKIP]
    for name in [d for d in dirs if d in ("__pycache__", ".pytest_cache")]:
        folders.append(Path(root, name))
        dirs.remove(name)
    targets += [Path(root, f) for f in files if f.endswith((".bak", ".bak2"))]

for path in targets + folders:
    print("remove " if delete else "would remove ", path)

if not delete:
    print(f"\n{len(targets)} files, {len(folders)} cache folders. Nothing deleted yet.")
    print("If the list looks right: python clean_project.py --delete")
    raise SystemExit

for path in targets:
    path.unlink()
for path in folders:
    shutil.rmtree(path, ignore_errors=True)
ignore = Path(".gitignore")
current = ignore.read_text(encoding="utf-8") if ignore.exists() else ""
missing = [line for line in IGNORE if line not in current.splitlines()]
if missing:
    ignore.write_text(current.rstrip("\n") + "\n" + "\n".join(missing) + "\n", encoding="utf-8")
Path(__file__).unlink()
print("\nDone. .gitignore updated.")