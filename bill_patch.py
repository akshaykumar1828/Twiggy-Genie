"""Itemised bill layout for the cart. Run after cart_patch.py: python bill_patch.py"""
from pathlib import Path

APP = Path("frontend/src/App.tsx")
START = '<div className="muted">{cart.restaurant_name}</div>'
END = '{!previewConfId ? ('

NEW = """<div style={{ fontWeight: 700, fontSize: 15 }}>{cart.restaurant_name}</div>
                <div className="muted" style={{ fontSize: 12, paddingBottom: 12, borderBottom: '1px solid #eee4da' }}>
                  {area ? `Near ${area} (approx., \u00a9 OpenStreetMap)` : place?.restaurant_city}
                </div>
                {cart.items.map((it) => {
                  const veg = (it as { veg_type?: string }).veg_type
                  const mark = veg === 'veg' ? '#0f8a3b' : veg === 'egg' ? '#c98a00' : '#b3261e'
                  return (
                    <div key={it.dish_id} style={{ display: 'flex', gap: 8, alignItems: 'center', padding: '12px 0' }}>
                      <span title={veg} style={{ width: 12, height: 12, border: `1.5px solid ${mark}`, display: 'grid', placeItems: 'center', flexShrink: 0 }}>
                        <span style={{ width: 6, height: 6, borderRadius: 6, background: mark }} />
                      </span>
                      <span style={{ flex: 1, fontSize: 13 }}>{it.name}</span>
                      <div className="qty-control">
                        <button onClick={() => updateQty(it.dish_id, it.quantity - 1)}>\u2212</button>
                        <span>{it.quantity}</span>
                        <button onClick={() => updateQty(it.dish_id, it.quantity + 1)}>+</button>
                      </div>
                      <span style={{ fontSize: 13, minWidth: 48, textAlign: 'right' }}>\u20b9{it.unit_price * it.quantity}</span>
                    </div>
                  )
                })}
                <div style={{ borderTop: '1px dashed #d9ccc0', paddingTop: 12, fontSize: 13 }}>
                  <div style={{ fontWeight: 700, marginBottom: 8 }}>Bill Details</div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                    <span className="muted">Item Total</span><span>\u20b9{cart.subtotal}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span className="muted">Delivery Fee{place?.distance_km != null ? ` | ${place.distance_km} km` : ''}</span>
                    <span>\u20b9{cart.delivery_fee}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 800, fontSize: 15, borderTop: '2px solid #2b2420', marginTop: 12, paddingTop: 10 }}>
                    <span>TO PAY</span><span>\u20b9{cart.total}</span>
                  </div>
                </div>
                <div style={{ background: '#faf6f1', borderRadius: 10, padding: 10, margin: '12px 0', fontSize: 12 }}>
                  <div style={{ fontWeight: 700 }}>Delivery in about {cart.eta_minutes} min</div>
                  <div className="muted">To: {user.address}</div>
                </div>
                """

raw = APP.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if "Bill Details" in text:
    raise SystemExit("Already applied. Nothing changed.")
if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
    raise SystemExit("Cart section not found (did cart_patch.py run?). Nothing changed.")
text = text[:text.index(START)] + NEW + text[text.index(END):]
APP.with_name("App.tsx.bill.bak").write_bytes(raw.encode("utf-8"))
if "\r\n" in raw:
    text = text.replace("\n", "\r\n")
APP.write_bytes(text.encode("utf-8"))
print("Updated the cart bill layout")