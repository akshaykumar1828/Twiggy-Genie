"""Sidebar suggestions from past orders. Run from the project root: python reorder_patch.py"""
from pathlib import Path

APP = Path("frontend/src/App.tsx")
ANCHOR = """          <div className="side-card">
            <div className="side-title">\u2661 Saved preferences</div>
"""
CARD = """          {(() => {
            // Most-ordered dishes first; ties go to the most recent (orders arrive newest first).
            const past = new Map<string, { id: string; name: string; price: number; venue: string; times: number }>()
            orders.filter(o => o.status !== 'CANCELLED').forEach(o => o.items.forEach(item => {
              const line = item as { dish_id: string; name: string; unit_price: number }
              const seen = past.get(line.dish_id)
              if (seen) seen.times += 1
              else past.set(line.dish_id, { id: line.dish_id, name: line.name, price: line.unit_price, venue: o.restaurant_name ?? '', times: 1 })
            }))
            const picks = [...past.values()].sort((a, b) => b.times - a.times).slice(0, 3)
            return (
              <div className="side-card">
                <div className="side-title">\u21bb Order again</div>
                {picks.length === 0 && <div className="muted">Your favourites will appear here after your first order.</div>}
                {picks.map(p => (
                  <div key={p.id} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 0', borderTop: '1px solid #f1e9e1' }}>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: 14 }}>{p.name}</div>
                      <div className="muted" style={{ fontSize: 12 }}>
                        {p.venue} \u00b7 \u20b9{p.price} last time{p.times > 1 ? ` \u00b7 ordered ${p.times} times` : ''}
                      </div>
                    </div>
                    <button type="button" disabled={adding || sending || placing} onClick={() => addDish(p.id)}
                      style={{ padding: '6px 12px', borderRadius: 8, border: '1px solid #9c2f1b', background: '#fff', color: '#9c2f1b', fontWeight: 700, fontSize: 13, cursor: 'pointer' }}>
                      Add
                    </button>
                  </div>
                ))}
              </div>
            )
          })()}

"""

raw = APP.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if "Order again" in text:
    raise SystemExit("Already applied. Nothing changed.")
if text.count(ANCHOR) != 1:
    raise SystemExit("Sidebar not found. Nothing changed.")
text = text.replace(ANCHOR, CARD + ANCHOR)
APP.with_name("App.tsx.reorder.bak").write_bytes(raw.encode("utf-8"))
if "\r\n" in raw:
    text = text.replace("\n", "\r\n")
APP.write_bytes(text.encode("utf-8"))
print("Added Order again to the sidebar")