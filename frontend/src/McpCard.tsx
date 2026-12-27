import { useState } from 'react'
import { getToken } from './api'

// In local development the backend runs on 8080; when deployed it shares the site's address.
const url = location.port === '5173' ? 'http://localhost:8080/mcp' : `${location.origin}/mcp`

export default function McpCard() {
  const [shown, setShown] = useState(false)
  const [note, setNote] = useState('')

  async function copy(value: string, label: string) {
    try {
      await navigator.clipboard.writeText(value)
      setNote(`${label} copied.`)
    } catch {
      setNote('Could not copy. Select the text and copy it by hand.')
    }
  }

  const box = { display: 'block', padding: 10, margin: '6px 0 10px', borderRadius: 8, background: '#faf4ed', wordBreak: 'break-all', fontSize: 13 } as const

  return (
    <section className="card-surface" style={{ marginTop: 16 }}>
      <h2 style={{ marginTop: 0 }}>Order from another AI app</h2>
      <p className="muted">
        Claude, Cursor or MCP Inspector can order for you. Your diet, allergies and budget still apply,
        and every order still needs a preview.
      </p>
      <strong>Server address</strong>
      <code style={box}>{url}</code>
      <button type="button" className="btn-ghost" onClick={() => copy(url, 'Address')}>Copy address</button>
      <p style={{ marginBottom: 0 }}><strong>Your access token</strong></p>
      <code style={box}>{shown ? getToken() : '••••••••••••••••••••••••'}</code>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button type="button" className="btn-ghost" onClick={() => setShown(!shown)}>{shown ? 'Hide token' : 'Show token'}</button>
        <button type="button" className="btn-ghost" onClick={() => copy(getToken() ?? '', 'Token')}>Copy token</button>
      </div>
      <p className="muted" style={{ marginBottom: 0 }}>
        This is your sign-in token, so treat it like a password. Send it as <code>Authorization: Bearer &lt;token&gt;</code>.
      </p>
      {note && <p role="status" style={{ marginBottom: 0 }}>{note}</p>}
    </section>
  )
}