import type { Suggestion } from './api'

// Only emit React text and known elements. Never render model HTML.
function bold(line: string) {
  return line.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    i % 2 ? <strong key={i}>{part.slice(2, -2)}</strong> : part)
}

function cells(line: string) {
  return line.trim().replace(/^\||\|$/g, '').split('|').map(value => value.trim())
}

export function Reply({ text }: { text: string }) {
  const lines = text.split(/\r?\n/)
  const blocks = []
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    const header = cells(line)
    const rule = cells(lines[i + 1] ?? '')
    if (header.length > 1 && rule.length === header.length && rule.every(v => /^:?-+:?$/.test(v))) {
      const rows = []
      i++
      while (lines[i + 1]?.includes('|')) rows.push(cells(lines[++i]))
      blocks.push(<div className="reply-table" key={i} tabIndex={0} role="region" aria-label="Comparison">
        <table>
          <thead><tr>{header.map((v, j) => <th key={j}>{bold(v)}</th>)}</tr></thead>
          <tbody>{rows.map((row, k) => <tr key={k}>
            {row.map((v, j) => <td key={j}>{bold(v)}</td>)}
          </tr>)}</tbody>
        </table>
      </div>)
    } else {
      blocks.push(<div key={i}>{bold(line)}{!line && <br />}</div>)
    }
  }
  return <div className="reply">{blocks}</div>
}

export function Pick({ dish, disabled, add }: {
  dish: Suggestion, disabled: boolean, add: (id: string) => Promise<void>
}) {
  return <div className="menu-pick">
    <div>
      <strong>{dish.name} · ₹{dish.price}</strong>
      <div>{dish.restaurant} · {dish.veg_type === 'nonveg' ? 'non-veg' : dish.veg_type}</div>
      <small>★ {dish.rating} · {dish.eta_minutes} min · Spice {dish.spice_level}/5</small>
      {dish.allergens.length > 0 && <div>Contains {dish.allergens.join(', ').replaceAll('_', ' ')}</div>}
    </div>
    <button type="button" className="prompt-chip" disabled={disabled}
      aria-label={'Add ' + dish.name} onClick={() => add(dish.id)}>+ Add</button>
  </div>
}

export function Bag() {
  return <svg aria-hidden="true" width="1em" height="1em" viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round">
    <path d="M4 7h16l1 14H3L4 7ZM8 10V6a4 4 0 0 1 8 0v4" />
  </svg>
}
