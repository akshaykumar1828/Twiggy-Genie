"""Turn the Browse sort dropdown into a button. Run after browse_patch.py: python sort_button.py"""
import re
from pathlib import Path

APP = Path("frontend/src/App.tsx")
STATE = "  const [sortBy, setSortBy] = useState('')\n"
BUTTON = """                <div style={{ position: 'relative' }}>
                  <button type="button" aria-expanded={sortOpen} onClick={() => setSortOpen(!sortOpen)}
                    style={{ padding: '9px 16px', borderRadius: 999, border: '1px solid #d9ccc0', cursor: 'pointer',
                      background: sortBy ? '#fdeadd' : '#fff', color: '#2b2420', fontWeight: 600 }}>
                    Sort by \u25be
                  </button>
                  {sortOpen && (
                    <div style={{ position: 'absolute', top: '110%', left: 0, zIndex: 20, width: 220, background: '#fff',
                      border: '1px solid #eee4da', borderRadius: 14, boxShadow: '0 8px 24px rgba(0,0,0,.14)', padding: 8 }}>
                      {[['price_low', 'Cost: low to high'], ['price_high', 'Cost: high to low'],
                        ['distance', 'Distance: nearest first']].map(([value, label]) => (
                        <label key={value} style={{ display: 'flex', gap: 10, padding: '10px 8px', cursor: 'pointer', color: '#2b2420' }}>
                          <input type="radio" name="sort" checked={sortBy === value}
                            onChange={() => { setSortBy(value); setSortOpen(false) }} />
                          {label}
                        </label>
                      ))}
                      <button type="button" className="btn-link" onClick={() => { setSortBy(''); setSortOpen(false) }}>
                        Clear sort
                      </button>
                    </div>
                  )}
                </div>
"""

raw = APP.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if "setSortOpen" in text:
    raise SystemExit("Already applied. Nothing changed.")
if text.count(STATE) != 1:
    raise SystemExit("Run browse_patch.py first. Nothing changed.")
text = text.replace(STATE, STATE + "  const [sortOpen, setSortOpen] = useState(false)\n")
text, count = re.subn(r'(?ms)^ *<select value=\{sortBy\}.*?</select>\n', lambda m: BUTTON, text)
if count != 1:
    raise SystemExit("Sort dropdown not found. Nothing changed.")
APP.with_name("App.tsx.sort.bak").write_bytes(raw.encode("utf-8"))
if "\r\n" in raw:
    text = text.replace("\n", "\r\n")
APP.write_bytes(text.encode("utf-8"))
print("Added the Sort by button")