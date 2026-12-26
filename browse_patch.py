"""Browse: open restaurants first, closed last, sort by price or distance.
Run from the project root, after add_hours.py and cart_patch.py: python browse_patch.py"""
from pathlib import Path

SHOP = Path("backend/app/services/commerce.py")
APP = Path("frontend/src/App.tsx")


def sub(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"Expected exactly one:\n{old}\nNothing changed.")
    return text.replace(old, new)


files = {p: p.read_bytes().decode("utf-8") for p in (SHOP, APP)}
shop, app = (files[p].replace("\r\n", "\n") for p in (SHOP, APP))
if '"open_now"' in shop:
    raise SystemExit("Already applied. Nothing changed.")
if "within_hours" not in shop or "haversine_km" not in shop:
    raise SystemExit("Run add_hours.py and cart_patch.py first. Nothing changed.")

band = '                "price_band": rest.price_band,\n'
shop = sub(shop, band, band + '''                "open_now": rest.is_open and within_hours(rest.open_hours),
                "distance_km": round(haversine_km(user.lat, user.lng, rest.lat, rest.lng), 1),
                "min_price": min(d["price"] for d in matched_dishes),
''')

state = "  const [minRating, setMinRating] = useState('')\n"
app = sub(app, state, state + "  const [sortBy, setSortBy] = useState('')\n")

fetch = "    const res = await apiFetch<{ restaurants: RestResult[] }>(`/api/restaurants?${params}`)\n"
app = sub(app, fetch, "    params.set('open_only', 'false')\n    params.set('limit', '50')\n" + fetch)

row = '<div className="filter-row">\n'
app = sub(app, row, row + '''                <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} aria-label="Sort by">
                  <option value="">Sort: rating</option>
                  <option value="price_low">Price: low to high</option>
                  <option value="price_high">Price: high to low</option>
                  <option value="distance">Distance: nearest</option>
                </select>
''')

app = sub(app, "                restaurants.map((r) => {\n", '''                [...restaurants].sort((a, b) => {
                  type S = { open_now: boolean; min_price: number; distance_km: number }
                  const x = a as typeof a & S, y = b as typeof b & S
                  const order = sortBy === 'price_low' ? x.min_price - y.min_price
                    : sortBy === 'price_high' ? y.min_price - x.min_price
                    : sortBy === 'distance' ? x.distance_km - y.distance_km : 0
                  return Number(y.open_now) - Number(x.open_now) || order  // closed always last
                }).map((r) => {
                  const info = r as typeof r & { open_now: boolean; min_price: number; distance_km: number; open_hours: string }
''')

app = sub(app, '<div key={r.id} className="rest-row">',
          '<div key={r.id} className="rest-row" style={{ opacity: info.open_now ? 1 : 0.5 }}>')

meta = "{r.cuisine} {top ? `\u00b7 ${top.name} \u00b7 \u20b9${top.price}` : ''}\n"
app = sub(app, meta, "{r.cuisine} \u00b7 from \u20b9{info.min_price} \u00b7 {info.distance_km} km\n"
          "                            {!info.open_now && <strong> \u00b7 Closed ({info.open_hours})</strong>}\n")

add = "style={{ padding: '7px 14px' }} onClick={() => addDish(d.id)}>"
app = sub(app, add, "style={{ padding: '7px 14px' }} disabled={!info.open_now} onClick={() => addDish(d.id)}>")

compile(shop, str(SHOP), "exec")
for path, text in ((SHOP, shop), (APP, app)):
    raw = files[path]
    path.with_name(path.name + ".browse.bak").write_bytes(raw.encode("utf-8"))
    if "\r\n" in raw:
        text = text.replace("\n", "\r\n")
    path.write_bytes(text.encode("utf-8"))
print("Updated Browse")