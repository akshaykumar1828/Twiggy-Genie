"""Show distance and restaurant area in the cart. Run from the project root: python cart_patch.py"""
from pathlib import Path

SHOP = Path("backend/app/services/commerce.py")
CONTRACTS = Path("genie/contracts.py")
APP = Path("frontend/src/App.tsx")

HOOK = """  // Restaurant area, looked up from its coordinates (OpenStreetMap, free).
  const place = cart as (Cart & {
    distance_km?: number | null; restaurant_city?: string | null
    restaurant_lat?: number | null; restaurant_lng?: number | null
  }) | null
  const [area, setArea] = useState('')
  useEffect(() => {
    const lat = place?.restaurant_lat
    const lng = place?.restaurant_lng
    setArea('')
    if (lat == null || lng == null) return
    const controller = new AbortController()
    fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=16&lat=${lat}&lon=${lng}`,
      { signal: controller.signal })
      .then(r => r.json())
      .then(r => setArea(String(r.display_name || '').split(', ').slice(0, 3).join(', ')))
      .catch(() => {})
    return () => controller.abort()
  }, [place?.restaurant_lat, place?.restaurant_lng])

"""

OLD_NAME = "<div className=\"muted\" style={{ marginBottom: 8 }}>{cart.restaurant_name}</div>\n"
NEW_NAME = """<div className="muted">{cart.restaurant_name}</div>
                <div className="muted" style={{ marginBottom: 8, fontSize: 12 }}>
                  {area ? `Near ${area} (approx., \u00a9 OpenStreetMap)` : place?.restaurant_city}
                </div>
"""
OLD_TOTAL = "Total \u20b9{cart.total} \u00b7 ~{cart.eta_minutes} min\n"
NEW_TOTAL = ("Total \u20b9{cart.total}{place?.distance_km != null ? ` \u00b7 about ${place.distance_km} km` : ''}"
             " \u00b7 ~{cart.eta_minutes} min\n")

FIELDS = '''        "restaurant_city": rest.city if rest else None,
        "restaurant_lat": rest.lat if rest else None,
        "restaurant_lng": rest.lng if rest else None,
        "distance_km": round(haversine_km(user.lat, user.lng, rest.lat, rest.lng), 1) if rest else None,
'''
TYPES = '''    restaurant_city: str | None = None
    restaurant_lat: float | None = None
    restaurant_lng: float | None = None
    distance_km: float | None = None
'''


def sub(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"Expected exactly one:\n{old}\nNothing changed.")
    return text.replace(old, new)


files = {p: p.read_bytes().decode("utf-8") for p in (SHOP, CONTRACTS, APP)}
text = {p: t.replace("\r\n", "\n") for p, t in files.items()}
if '"distance_km"' in text[SHOP]:
    raise SystemExit("Already applied. Nothing changed.")

name_line = '        "restaurant_name": rest.name if rest else None,\n'
text[SHOP] = sub(text[SHOP], "    find_allergen_conflicts,\n", "    find_allergen_conflicts,\n    haversine_km,\n")
text[SHOP] = sub(text[SHOP], name_line, name_line + FIELDS)
flag = "    requires_high_value_confirm: bool\n    is_open: bool\n"
text[CONTRACTS] = sub(text[CONTRACTS], flag, flag + TYPES)
text[APP] = sub(text[APP], "  if (loadingAuth) {\n", HOOK + "  if (loadingAuth) {\n")
text[APP] = sub(text[APP], OLD_NAME, NEW_NAME)
text[APP] = sub(text[APP], OLD_TOTAL, NEW_TOTAL)

for path in (SHOP, CONTRACTS):
    compile(text[path], str(path), "exec")
for path, raw in files.items():
    path.with_name(path.name + ".cart.bak").write_bytes(raw.encode("utf-8"))
    out = text[path].replace("\n", "\r\n") if "\r\n" in raw else text[path]
    path.write_bytes(out.encode("utf-8"))
print("Added distance and restaurant area to the cart")