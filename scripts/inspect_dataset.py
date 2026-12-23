import json
from pathlib import Path

raw_dir = Path("data/raw")
json_files = sorted(raw_dir.rglob("*.json"))

print("JSON files found:", [str(p) for p in json_files])
for path in json_files:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        print(f"\n=== {path.name} (list, len={len(data)}) ===")
        if data:
            print("Keys:", list(data[0].keys()))
            print("Sample:", json.dumps(data[0], indent=2, ensure_ascii=False)[:600])
    elif isinstance(data, dict):
        print(f"\n=== {path.name} (dict, keys={list(data.keys())}) ===")
        for k, v in data.items():
            if isinstance(v, list):
                print(f"  {k}: list len={len(v)}")