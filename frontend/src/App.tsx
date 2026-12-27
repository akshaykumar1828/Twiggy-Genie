import McpCard from './McpCard'
import './chat-theme.css'
import { Bag, Pick, Reply } from './Reply'
import { useEffect, useRef, useState } from 'react'
import {
  apiFetch,
  followOrder,
  getToken,
  setToken,
  streamChat,
  type Cart,
  type Order,
  type Suggestion,
  type ToolCall,
  type User,
} from './api'

type Tab = 'genie' | 'browse' | 'orders' | 'profile'
type Msg = { role: 'user' | 'bot'; text: string; tools?: ToolCall[]; suggestions?: Suggestion[] }

const ALLERGENS = ['dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree nut']
const CITIES = ['Bengaluru', 'Hyderabad', 'Mumbai', 'Delhi', 'Pune', 'Chennai']
const DIET_LABELS: Record<User['diet'], string> = {
  veg: 'Vegetarian',
  jain: 'Jain',
  eggetarian: 'Eggetarian',
  nonveg: 'Non-vegetarian',
}

interface RestResult {
  id: string
  name: string
  city: string
  cuisine: string
  description: string
  rating: number
  is_open: boolean
  matching_dishes: {
    id: string
    name: string
    veg_type: string
    spice_level: number
    price: number
    eta_minutes: number
    rating: number
  }[]
}

function BowlLogo({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
      <path d="M5 14h18a9 9 0 0 1-18 0Z" />
      <path d="M9 22h10" />
      <path d="M10 10c0-2 1.5-2 1.5-4" />
      <path d="M14 10c0-2 1.5-2 1.5-4" />
      <path d="M18 10c0-2 1.5-2 1.5-4" />
    </svg>
  )
}

function HeroBowlArt() {
  return (
    <svg width="150" height="120" viewBox="0 0 140 110" fill="none" stroke="#9c2f1b" strokeWidth="5.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M28 58h84c-3 24-20 38-42 38S31 82 28 58Z" />
      <path d="M46 102h48" />
      <path d="M52 44c-5-8 5-14 0-22" />
      <path d="M70 42c-5-8 5-14 0-22" />
      <path d="M88 44c-5-8 5-14 0-22" />
      <path d="M104 42l12-20" />
      <path d="M116 14l2 6 6 2-6 2-2 6-2-6-6-2 6-2 2-6Z" fill="#9c2f1b" stroke="none" />
    </svg>
  )
}

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [loadingAuth, setLoadingAuth] = useState(true)
  const [tab, setTab] = useState<Tab>('genie')

  // Auth form
  const [isSignup, setIsSignup] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [city, setCity] = useState('Bengaluru')
  const [diet, setDiet] = useState<User['diet']>('veg')
  const [address, setAddress] = useState('')
  const [lat, setLat] = useState('')
  const [lng, setLng] = useState('')
  const [budget, setBudget] = useState('')
  const [selectedAllergens, setSelectedAllergens] = useState<string[]>([])
  const [authError, setAuthError] = useState('')

  // Genie Chat + Cart
  const [messages, setMessages] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const feed = useRef<HTMLDivElement>(null)
  const [progress, setProgress] = useState('')
  const [trackingError, setTrackingError] = useState(false)
  const [sending, setSending] = useState(false)
  const [cart, setCart] = useState<Cart | null>(null)
  const [secondApproval, setSecondApproval] = useState(false)
  const [placing, setPlacing] = useState(false)
  const [previewConfId, setPreviewConfId] = useState<string | null>(null)
  const [cartNotice, setCartNotice] = useState('')

  // Browse
  const [searchQ, setSearchQ] = useState('')
  const [maxPrice, setMaxPrice] = useState('')
  const [maxEta, setMaxEta] = useState('')
  const [minRating, setMinRating] = useState('')
  const [sortBy, setSortBy] = useState('')
  const [sortOpen, setSortOpen] = useState(false)
  const [restaurants, setRestaurants] = useState<RestResult[]>([])
  const [expandedRestId, setExpandedRestId] = useState<string | null>(null)

  // Orders
  const [orders, setOrders] = useState<Order[]>([])

  // Profile form
  const [pCity, setPCity] = useState('Bengaluru')
  const [pDiet, setPDiet] = useState<User['diet']>('veg')
  const [pAddress, setPAddress] = useState('')
  const [pLat, setPLat] = useState('')
  const [pLng, setPLng] = useState('')
  const [pBudget, setPBudget] = useState('')
  const [pAllergens, setPAllergens] = useState<string[]>([])
  const [pMsg, setPMsg] = useState('')

  async function loadUserData() {
    const [meRes, cartRes, ordRes] = await Promise.all([
      apiFetch<{ user: User }>('/api/auth/me'),
      apiFetch<Cart>('/api/cart'),
      apiFetch<{ orders: Order[] }>('/api/orders'),
    ])
    setUser(meRes.user)
    setCart(cartRes)
    setOrders(ordRes.orders)
    setPCity(meRes.user.city)
    setPDiet(meRes.user.diet)
    setPAddress(meRes.user.address)
    setPBudget(meRes.user.default_budget ? String(meRes.user.default_budget) : '')
    setPAllergens(meRes.user.allergens || [])
  }

  useEffect(() => {
    if (!getToken()) {
      setLoadingAuth(false)
      return
    }
    loadUserData()
      .catch(() => setToken(null))
      .finally(() => setLoadingAuth(false))
  }, [])

  const active = orders.find(o => !['DELIVERED', 'CANCELLED'].includes(o.status))
  const activeId = active?.order_id
  useEffect(() => {
    if (!activeId || !user) return
    const controller = new AbortController()
    let timer: number | undefined
    async function listen(id: string) {
      try {
        await followOrder(id, controller.signal, status => {
          if (controller.signal.aborted) return
          setTrackingError(false)
          setOrders(prev => prev.map(o => o.order_id === id ? { ...o, status } : o))
          if (['DELIVERED', 'CANCELLED'].includes(status)) {
            setMessages(prev => [...prev, { role: 'bot', text: `Order ${id} · ${status.toLowerCase()}` }])
          }
        })
      } catch {
        if (!controller.signal.aborted) {
          setTrackingError(true)
          timer = window.setTimeout(() => listen(id), 5000)
        }
      }
    }
    void listen(activeId)
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [activeId, user])

  useEffect(() => {
    const panel = feed.current
    const last = panel?.lastElementChild
    if (!panel || !last) return
    const start = last.getBoundingClientRect().top - panel.getBoundingClientRect().top + panel.scrollTop
    panel.scrollTop = Math.min(panel.scrollHeight - panel.clientHeight, start - 8)
  }, [messages, progress, tab])

  useEffect(() => {
    if (!user || tab !== 'orders') return
    const controller = new AbortController()
    apiFetch<{ orders: Order[] }>('/api/orders', { signal: controller.signal })
      .then(r => setOrders(r.orders))
      .catch(() => { if (!controller.signal.aborted) setTrackingError(true) })
    return () => controller.abort()
  }, [user, tab])

  useEffect(() => {
    if (user && tab === 'browse') runBrowse()
  }, [user, tab, maxPrice, maxEta, minRating])

  function toggleAllergen(list: string[], setter: (v: string[]) => void, item: string) {
    setter(list.includes(item) ? list.filter((x) => x !== item) : [...list, item])
  }

  function useLocation(setLatFn: (v: string) => void, setLngFn: (v: string) => void) {
    if (!navigator.geolocation) return
    navigator.geolocation.getCurrentPosition((pos) => {
      setLatFn(pos.coords.latitude.toFixed(5))
      setLngFn(pos.coords.longitude.toFixed(5))
    })
  }

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault()
    setAuthError('')
    try {
      const endpoint = isSignup ? '/api/auth/signup' : '/api/auth/login'
      const body = isSignup
        ? {
            email,
            password,
            name: email.split('@')[0] || 'Twiggy User',
            city,
            address: address.trim() || `Central ${city}`,
            diet,
            allergens: selectedAllergens,
            default_budget: Number(budget) > 0 ? Number(budget) : 500,
          }
        : { email, password }
      const res = await apiFetch<{ token: string; user: User }>(endpoint, {
        method: 'POST',
        body: JSON.stringify(body),
      })
      setToken(res.token)
      await loadUserData()
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Authentication failed')
    }
  }

  async function handleLogout() {
    await apiFetch('/api/auth/logout', { method: 'POST' }).catch(() => {})
    setToken(null)
    setUser(null)
    setCart(null)
    setOrders([])
    setMessages([])
  }

  async function sendMessage(text: string) {
    const clean = text.trim()
    if (!clean || sending || adding) return
    setPreviewConfId(null)
    setInput('')
    setSending(true)
    const tools: ToolCall[] = []
    const session = getToken()
    setMessages((m) => [...m, { role: 'user', text: clean }])

    try {
      await streamChat(clean, {
        onTool: tc => {
          tools.push(tc)
          setProgress(tc.tool.replaceAll('_', ' '))
        },
        onCart: (c) => { if (getToken() === session) setCart(c) },
        onReply: (reply, suggestions) => getToken() === session && setMessages((m) => [...m, { role: 'bot', text: reply, suggestions, tools: [...tools] }]),
        onError: (msg) => getToken() === session && setMessages((m) => [...m, { role: 'bot', text: `Error: ${msg}`, tools: [...tools] }]),
        onDone: () => {
          if (getToken() !== session) return
          setSending(false)
          apiFetch<{ orders: Order[] }>('/api/orders').then(r => { if (getToken() === session) setOrders(r.orders) }).catch(() => setTrackingError(true))
        },
      })
    } catch {
      setMessages(m => [...m, { role: 'bot', text: 'Connection lost. Check your cart before retrying.' }])
    } finally {
      setProgress('')
      setSending(false)
    }
  }

  async function runBrowse() {
    const params = new URLSearchParams()
    if (searchQ.trim()) params.set('query', searchQ.trim())
    if (maxPrice) params.set('max_price', maxPrice)
    if (maxEta) params.set('max_eta', maxEta)
    if (minRating) params.set('min_rating', minRating)
    params.set('open_only', 'false')
    params.set('limit', '50')
    const res = await apiFetch<{ restaurants: RestResult[] }>(`/api/restaurants?${params}`)
    setRestaurants(res.restaurants)
  }

  const [adding, setAdding] = useState(false)

  async function addDish(dishId: string) {
    if (adding || sending || placing) return
    const session = getToken()
    setAdding(true)
    setCartNotice('')
    setPreviewConfId(null)
    try {
      const updated = await apiFetch<Cart>('/api/cart/items', {
        method: 'POST',
        body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
      })
      if (session !== getToken()) return
      setCart(updated)
      setSecondApproval(false)
      if (tab === 'genie') {
        const item = updated.items.find(line => line.dish_id === dishId)
        if (item) setMessages(previous => [...previous, {
          role: 'bot', text: `Added ${item.name}. Cart total ₹${updated.total} including delivery. Type preview to review.`,
        }])
      }
    } catch (err) {
      if (session === getToken()) alert(err instanceof Error ? err.message : 'Cannot add dish')
    } finally {
      setAdding(false)
    }
  }

  async function updateQty(dishId: string, qty: number) {
    setCartNotice('')
    setPreviewConfId(null)
    try {
      setCart(
        await apiFetch<Cart>(`/api/cart/items/${dishId}`, {
          method: 'PUT',
          body: JSON.stringify({ quantity: qty }),
        })
      )
    } catch (err) {
      setCartNotice(err instanceof Error ? err.message : 'Failed to update')
    }
  }

  async function handlePreview() {
    setCartNotice('')
    try {
      const res = await apiFetch<{ confirmation_id: string; requires_high_value_confirm: boolean; cart: Cart }>(
        '/api/orders/preview',
        { method: 'POST' }
      )
      setSecondApproval(false)
      setCart(res.cart)
      setPreviewConfId(res.confirmation_id)
      setCartNotice(
        res.requires_high_value_confirm
          ? 'Above ₹2,000. Two separate confirmations are required.'
          : 'Preview ready. Click Confirm & Place Order.'
      )
    } catch (err) {
      setCartNotice(err instanceof Error ? err.message : 'Preview failed')
    }
  }

  async function handlePlaceOrder() {
    if (!previewConfId || placing) return
    setPlacing(true)
    setCartNotice('')
    try {
      const ord = await apiFetch<Order | { second_approval_required: true }>('/api/orders', {
        method: 'POST',
        body: JSON.stringify({
          confirmation_id: previewConfId,
          confirm_high_value: secondApproval,
        }),
      })
      if ('second_approval_required' in ord) {
        setSecondApproval(true)
        setCartNotice(`Confirm again to place this ₹${cart?.total} order.`)
        return
      }
      setPreviewConfId(null)
      setCart(await apiFetch<Cart>('/api/cart'))
      setOrders((o) => [ord, ...o])
      setTab('orders')
    } catch (err) {
      setPreviewConfId(null)
      setCartNotice(err instanceof Error ? err.message : 'Order failed')
    } finally {
      setPlacing(false)
    }
  }

  async function cancelOrder(orderId: string) {
    try {
      const updated = await apiFetch<Order>(`/api/orders/${orderId}/cancel`, { method: 'POST' })
      setOrders((list) => list.map((o) => (o.order_id === orderId ? updated : o)))
    } catch (err) {
      alert(err instanceof Error ? err.message : 'Cannot cancel order')
    }
  }

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault()
    setPMsg('')
    try {
      const res = await apiFetch<{ user: User }>('/api/auth/profile', {
        method: 'PUT',
        body: JSON.stringify({
          city: pCity,
          diet: pDiet,
          address: pAddress.trim() || `Central ${pCity}`,
          allergens: pAllergens,
          default_budget: Number(pBudget) > 0 ? Number(pBudget) : 500,
        }),
      })
      setUser(res.user)
      setPMsg('Preferences saved.')
    } catch (err) {
      setPMsg(err instanceof Error ? err.message : 'Could not save preferences')
    }
  }

  // Restaurant area, looked up from its coordinates (OpenStreetMap, free).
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

  const signedIn = Boolean(user)
  useEffect(() => {
    if (signedIn) apiFetch('/api/chat/reset', { method: 'POST' }).catch(() => {})
  }, [signedIn])

  if (loadingAuth) {
    return <div style={{ padding: 48, textAlign: 'center', color: '#6e6259' }}>Loading Twiggy Genie…</div>
  }

  if (!user) {
    return (
      <div className="auth-split">
        <div className="auth-hero">
          <div className="brand-mark white">
            <BowlLogo size={26} />
            <span>twiggy</span>
          </div>
          <div>
            <div className="auth-eyebrow">TWIGGY GENIE</div>
            <h1 className="auth-headline">
              Good food.<br />
              <em>Your rules.</em>
            </h1>
            <p className="auth-sub">
              Find something you&apos;ll love, within your budget and dietary preferences.
            </p>
          </div>
          <div className="auth-art-wrap">
            <div className="auth-circle">
              <HeroBowlArt />
            </div>
          </div>
        </div>

        <div className="auth-form-side">
          <form className="auth-form-box" onSubmit={handleAuth}>
            <h2>{isSignup ? 'Create your account' : 'Welcome back'}</h2>

            {!isSignup ? (
              <>
                <div className="field">
                  <label>Email</label>
                  <input type="email" placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} required />
                </div>
                <div className="field">
                  <label>Password</label>
                  <input type="password" placeholder="Enter password" value={password} onChange={(e) => setPassword(e.target.value)} required />
                </div>
              </>
            ) : (
              <>
                <div className="grid-2">
                  <div className="field">
                    <label>Email</label>
                    <input type="email" placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} required />
                  </div>
                  <div className="field">
                    <label>Password</label>
                    <input type="password" placeholder="6+ characters" value={password} onChange={(e) => setPassword(e.target.value)} required />
                  </div>
                </div>
                <div className="grid-2">
                  <div className="field">
                    <label>City</label>
                    <select value={city} onChange={(e) => setCity(e.target.value)}>
                      {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </div>
                  <div className="field">
                    <label>Diet</label>
                    <select value={diet} onChange={(e) => setDiet(e.target.value as User['diet'])}>
                      <option value="veg">Vegetarian</option>
                      <option value="jain">Jain</option>
                      <option value="eggetarian">Eggetarian</option>
                      <option value="nonveg">Non-vegetarian</option>
                    </select>
                  </div>
                </div>
                <div className="field">
                  <label>Delivery address</label>
                  <input placeholder="Flat, street and area" value={address} onChange={(e) => setAddress(e.target.value)} />
                </div>
                <button type="button" className="loc-btn" onClick={() => useLocation(setLat, setLng)}>
                  ⌖ Use my location for ETA
                </button>
                <div className="grid-2">
                  <div className="field">
                    <label>Latitude</label>
                    <input placeholder="Optional" value={lat} onChange={(e) => setLat(e.target.value)} />
                  </div>
                  <div className="field">
                    <label>Longitude</label>
                    <input placeholder="Optional" value={lng} onChange={(e) => setLng(e.target.value)} />
                  </div>
                </div>
                <div className="field">
                  <label>Order budget (₹)</label>
                  <input type="number" placeholder="Optional" value={budget} onChange={(e) => setBudget(e.target.value)} />
                </div>
                <div className="field">
                  <label>Allergens to exclude</label>
                  <div className="pill-group">
                    {ALLERGENS.map((a) => (
                      <button
                        type="button"
                        key={a}
                        className={`pill-toggle ${selectedAllergens.includes(a) ? 'selected' : ''}`}
                        onClick={() => toggleAllergen(selectedAllergens, setSelectedAllergens, a)}
                      >
                        {a}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}

            {authError && <div className="err-text">{authError}</div>}
            <button type="submit" className="btn-primary">
              {isSignup ? 'Create account →' : 'Sign in →'}
            </button>
            <div style={{ textAlign: 'center', marginTop: 4 }}>
              <button type="button" className="btn-link" onClick={() => { setIsSignup(!isSignup); setAuthError('') }}>
                {isSignup ? 'Already registered? Sign in' : 'New to Twiggy? Create an account'}
              </button>
            </div>
          </form>
        </div>
      </div>
    )
  }

  const cartCount = cart ? cart.items.reduce((s, i) => s + i.quantity, 0) : 0

  return (
    <div>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand-mark" onClick={() => setTab('genie')}>
            <BowlLogo size={24} />
            <span>twiggy</span>
          </div>
          <nav className="nav-pills">
            <button className={`nav-pill ${tab === 'genie' ? 'active' : ''}`} onClick={() => setTab('genie')}>
              ✦ Genie
            </button>
            <button className={`nav-pill ${tab === 'browse' ? 'active' : ''}`} onClick={() => setTab('browse')}>
              Ψ Browse
            </button>
            <button className={`nav-pill ${tab === 'orders' ? 'active' : ''}`} onClick={() => setTab('orders')}>
              ◔ Orders
            </button>
            <button className={`nav-pill ${tab === 'profile' ? 'active' : ''}`} onClick={() => setTab('profile')}>
              ○ Profile
            </button>
          </nav>
          <div className="city-tag">⌖ {user.city}</div>
        </div>
      </header>

      <div className="app-container">
        <main>
          {tab === 'genie' && (
            <section className="card-surface genie-card">
              <div className="genie-head">
                <span className="genie-badge">✦ Genie</span>
                {messages.length > 0 ? (
                  <button
                    className="btn-ghost"
                    style={{ padding: '5px 12px', fontSize: 13 }}
                    disabled={sending}
                    onClick={async () => {
                      try {
                        await apiFetch('/api/chat/reset', { method: 'POST' })
                        setMessages([])
                      } catch {
                        setMessages(m => [...m, { role: 'bot', text: 'Could not reset chat. Try again.' }])
                      }
                    }}
                  >
                    New chat
                  </button>
                ) : (
                  <span className="muted">Ordering assistant</span>
                )}
              </div>

              {active && (
                <button className="delivery-strip" onClick={() => setTab('orders')}>
                  <span>{active.restaurant_name} · ₹{active.total}</span>
                  <strong aria-live="polite">{trackingError ? 'Reconnecting…' : active.status.replaceAll('_', ' ').toLowerCase()} →</strong>
                </button>
              )}
              {messages.length === 0 ? (
                <div className="genie-empty">
                  <div className="genie-icon-box">
                    <BowlLogo size={28} />
                  </div>
                  <h1 className="genie-title">
                    What are you<br />
                    <em>craving today?</em>
                  </h1>
                  <p className="genie-sub">
                    Tell me a dish, a budget or a delivery time.<br />
                    I&apos;ll check the menu against your preferences.
                  </p>
                  <div className="chip-row">
                    {['Spicy veg under ₹300', 'Something mild under ₹400', 'Dessert under ₹200'].map((prompt) => (
                      <button key={prompt} className="prompt-chip" onClick={() => sendMessage(prompt)}>
                        {prompt}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="chat-stream" ref={feed} role="log">
                  {messages.map((m, i) => (
                    <div key={i} className={`bubble ${m.role}`}>
                      {m.role === 'bot' ? <Reply text={m.text} /> : <div>{m.text}</div>}
                      {m.suggestions?.map(d => <Pick key={d.id} dish={d} add={addDish}
                        disabled={adding || sending || placing} />)}
                      {m.tools && m.tools.length > 0 && (
                        <details className="tool-trace">
                          <summary>Tool calls ({m.tools.length})</summary>
                          {m.tools.map((tc, j) => (
                            <pre key={j}>{tc.tool.replaceAll('_', ' ')} · {JSON.stringify(tc.args, null, 2)}</pre>
                          ))}
                        </details>
                      )}
                    </div>
                  ))}
                  {sending && <div className="bubble bot muted">{progress || 'Checking your request'}…</div>}
                </div>
              )}

              {!sending && messages.at(-1)?.role === 'bot' && messages.at(-1)?.text.includes('Reply yes') && (
                <div className="chip-row">
                  <button className="prompt-chip" onClick={() => sendMessage('yes')}>Yes, confirm ₹{cart?.total}</button>
                  <button className="prompt-chip" onClick={() => sendMessage('no')}>No, keep cart</button>
                </div>
              )}
              <form
                className="chat-composer"
                onSubmit={(e) => {
                  e.preventDefault()
                  sendMessage(input)
                }}
              >
                <input
                  placeholder="Ask Genie in English or Hinglish..."
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                />
                <button type="submit" className="send-btn" disabled={adding || sending || !input.trim()} aria-label="Send">
                  ↑
                </button>
              </form>
            </section>
          )}

          {tab === 'browse' && (
            <section className="card-surface">
              <h1 className="page-title">Explore nearby</h1>
              <form
                className="search-bar"
                onSubmit={(e) => {
                  e.preventDefault()
                  runBrowse()
                }}
              >
                <span className="muted">⌕</span>
                <input
                  placeholder="Dish, cuisine or restaurant"
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                />
              </form>
              <div className="filter-row">
                <div style={{ position: 'relative' }}>
                  <button type="button" aria-expanded={sortOpen} onClick={() => setSortOpen(!sortOpen)}
                    style={{ padding: '9px 16px', borderRadius: 999, border: '1px solid #d9ccc0', cursor: 'pointer',
                      background: sortBy ? '#fdeadd' : '#fff', color: '#2b2420', fontWeight: 600 }}>
                    Sort by ▾
                  </button>
                  {sortOpen && (
                    <div style={{ position: 'absolute', top: '110%', left: 0, zIndex: 20, width: 220, background: '#fff',
                      border: '1px solid #eee4da', borderRadius: 14, boxShadow: '0 8px 24px rgba(0,0,0,.14)', padding: 8 }}>
                      {[['price_low', 'Cost: low to high'], ['price_high', 'Cost: high to low'],
                        ['distance', 'Distance: nearest first']].map(([value, label]) => (
                        <label key={value} style={{ display: 'flex', alignItems: 'center', gap: 10, margin: 0, padding: '9px 8px',
                          fontSize: 14, fontWeight: 500, whiteSpace: 'nowrap', cursor: 'pointer', color: '#2b2420' }}>
                          <input type="radio" name="sort" checked={sortBy === value}
                            style={{ width: 16, height: 16, minWidth: 16, margin: 0, padding: 0, flex: 'none', accentColor: '#9c2f1b' }}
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
                <select value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)}>
                  <option value="">Any price</option>
                  <option value="200">Under ₹200</option>
                  <option value="300">Under ₹300</option>
                  <option value="500">Under ₹500</option>
                </select>
                <select value={maxEta} onChange={(e) => setMaxEta(e.target.value)}>
                  <option value="">Any ETA</option>
                  <option value="25">Under 25 min</option>
                  <option value="35">Under 35 min</option>
                  <option value="45">Under 45 min</option>
                </select>
                <select value={minRating} onChange={(e) => setMinRating(e.target.value)}>
                  <option value="">Any rating</option>
                  <option value="4.0">4.0+</option>
                  <option value="4.5">4.5+</option>
                </select>
              </div>
              {restaurants.length === 0 ? (
                <p className="muted">No matching restaurants found for your preferences.</p>
              ) : (
                [...restaurants].sort((a, b) => {
                  type S = { open_now: boolean; min_price: number; distance_km: number }
                  const x = a as typeof a & S, y = b as typeof b & S
                  const order = sortBy === 'price_low' ? x.min_price - y.min_price
                    : sortBy === 'price_high' ? y.min_price - x.min_price
                    : sortBy === 'distance' ? x.distance_km - y.distance_km : 0
                  return Number(y.open_now) - Number(x.open_now) || order  // closed always last
                }).map((r) => {
                  const info = r as typeof r & { open_now: boolean; min_price: number; distance_km: number; open_hours: string }
                  const top = r.matching_dishes[0]
                  const isOpen = expandedRestId === r.id
                  return (
                    <div key={r.id} className="rest-row" style={{ opacity: info.open_now ? 1 : 0.5 }}>
                      <div className="rest-head" onClick={() => setExpandedRestId(isOpen ? null : r.id)}>
                        <div>
                          <div className="rest-name">{r.name}</div>
                          <div className="rest-meta">
                            {r.cuisine} · from ₹{info.min_price} · {info.distance_km} km
                            {!info.open_now && <strong> · Closed ({info.open_hours})</strong>}
                          </div>
                        </div>
                        <div className="rest-right">
                          <div className="rating">★ {r.rating}</div>
                          <div className="muted">{top ? `${top.eta_minutes} min` : ''}</div>
                        </div>
                      </div>
                      {isOpen && (
                        <div className="dish-list">
                          {r.matching_dishes.map((d) => (
                            <div key={d.id} className="dish-row">
                              <div>
                                <div style={{ fontWeight: 600 }}>{d.name}</div>
                                <div className="muted">₹{d.price} · {d.eta_minutes} min · spice {d.spice_level}</div>
                              </div>
                              <button className="btn-primary" style={{ padding: '7px 14px' }} disabled={!info.open_now} onClick={() => addDish(d.id)}>
                                Add
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )
                })
              )}
            </section>
          )}

          {tab === 'orders' && (
            <section className="card-surface">
              <h1 className="page-title" style={{ marginBottom: 6 }}>Orders</h1>
              <p className="muted" style={{ marginTop: 0, marginBottom: 16 }}>
                Delivery is simulated. Cancel before preparation starts.
              </p>
              {orders.length === 0 ? (
                <p className="muted">You haven&apos;t placed any orders yet.</p>
              ) : (
                orders.map((o) => {
                  const st = o.status.toLowerCase()
                  const cls = st === 'cancelled' ? 'cancelled' : st === 'delivered' ? 'delivered' : 'active'
                  return (
                    <div key={o.order_id} className="order-row">
                      <div>
                        <div style={{ fontWeight: 700 }}>{o.restaurant_name}</div>
                        <div className="muted">
                          {o.items.map((i) => `${i.quantity} × ${i.name}`).join(', ')} · ₹{o.total}
                        </div>
                        <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
                          {new Date(o.created_at).toLocaleString('en-IN')}
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        {['PLACED', 'ACCEPTED'].includes(o.status) && (
                          <button className="btn-danger-outline" onClick={() => cancelOrder(o.order_id)}>
                            Cancel
                          </button>
                        )}
                        <span className={`status-pill ${cls}`}>{st}</span>
                      </div>
                    </div>
                  )
                })
              )}
            </section>
          )}

          {tab === 'profile' && (
            <form className="card-surface" style={{ display: 'flex', flexDirection: 'column', gap: 16 }} onSubmit={saveProfile}>
              <h1 className="page-title" style={{ marginBottom: 4 }}>Delivery &amp; preferences</h1>
              <div className="grid-2">
                <div className="field">
                  <label>City</label>
                  <select value={pCity} onChange={(e) => setPCity(e.target.value)}>
                    {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </div>
                <div className="field">
                  <label>Diet</label>
                  <select value={pDiet} onChange={(e) => setPDiet(e.target.value as User['diet'])}>
                    <option value="veg">Vegetarian</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-vegetarian</option>
                  </select>
                </div>
              </div>
              <div className="field">
                <label>Delivery address</label>
                <input value={pAddress} onChange={(e) => setPAddress(e.target.value)} />
              </div>
              <button type="button" className="loc-btn" onClick={() => useLocation(setPLat, setPLng)}>
                ⌖ Use my location for ETA
              </button>
              <div className="grid-2">
                <div className="field">
                  <label>Latitude</label>
                  <input placeholder="Optional" value={pLat} onChange={(e) => setPLat(e.target.value)} />
                </div>
                <div className="field">
                  <label>Longitude</label>
                  <input placeholder="Optional" value={pLng} onChange={(e) => setPLng(e.target.value)} />
                </div>
              </div>
              <div className="field">
                <label>Order budget (₹)</label>
                <input type="number" placeholder="Optional" value={pBudget} onChange={(e) => setPBudget(e.target.value)} />
              </div>
              <div className="field">
                <label>Allergens to exclude</label>
                <div className="pill-group">
                  {ALLERGENS.map((a) => (
                    <button
                      type="button"
                      key={a}
                      className={`pill-toggle ${pAllergens.includes(a) ? 'selected' : ''}`}
                      onClick={() => toggleAllergen(pAllergens, setPAllergens, a)}
                    >
                      {a}
                    </button>
                  ))}
                </div>
              </div>
              <div className="muted">Saving updates your active guardrails immediately.</div>
              <button type="submit" className="btn-primary">Save changes →</button>
              {pMsg && <div className="muted">{pMsg}</div>}
              <div style={{ paddingTop: 6 }}>
                <button type="button" className="btn-link" style={{ fontWeight: 500 }} onClick={handleLogout}>
                  ↪ Sign out
                </button>
              </div>
            </form>
          )}
          {tab === 'profile' && <McpCard />}
        </main>

        <aside className="sidebar">
          <div className="side-card">
            <div className="side-title"><Bag /> Your cart · {cartCount}</div>
            {!cart || cart.items.length === 0 ? (
              <div className="cart-empty">
                <div style={{ fontSize: 28, color: '#b7aea5' }}><Bag /></div>
                <div className="cart-empty-title">Ready when you are</div>
                <div className="muted" style={{ marginBottom: 14 }}>Choose a dish or ask Genie.</div>
                <button className="btn-link" onClick={() => setTab('browse')}>Browse restaurants</button>
              </div>
            ) : (
              <div>
                <div style={{ fontWeight: 700, fontSize: 15 }}>{cart.restaurant_name}</div>
                <div className="muted" style={{ fontSize: 12, paddingBottom: 12, borderBottom: '1px solid #eee4da' }}>
                  {area ? `Near ${area} (approx., © OpenStreetMap)` : place?.restaurant_city}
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
                        <button onClick={() => updateQty(it.dish_id, it.quantity - 1)}>−</button>
                        <span>{it.quantity}</span>
                        <button onClick={() => updateQty(it.dish_id, it.quantity + 1)}>+</button>
                      </div>
                      <span style={{ fontSize: 13, minWidth: 48, textAlign: 'right' }}>₹{it.unit_price * it.quantity}</span>
                    </div>
                  )
                })}
                <div style={{ borderTop: '1px dashed #d9ccc0', paddingTop: 12, fontSize: 13 }}>
                  <div style={{ fontWeight: 700, marginBottom: 8 }}>Bill Details</div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                    <span className="muted">Item Total</span><span>₹{cart.subtotal}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span className="muted">Delivery Fee{place?.distance_km != null ? ` | ${place.distance_km} km` : ''}</span>
                    <span>₹{cart.delivery_fee}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 800, fontSize: 15, borderTop: '2px solid #2b2420', marginTop: 12, paddingTop: 10 }}>
                    <span>TO PAY</span><span>₹{cart.total}</span>
                  </div>
                </div>
                <div style={{ background: '#faf6f1', borderRadius: 10, padding: 10, margin: '12px 0', fontSize: 12 }}>
                  <div style={{ fontWeight: 700 }}>Delivery in about {cart.eta_minutes} min</div>
                  <div className="muted">To: {user.address}</div>
                </div>
                {!previewConfId ? (
                  <button className="btn-primary" style={{ width: '100%' }} onClick={handlePreview}>
                    Preview order →
                  </button>
                ) : (
                  <button className="btn-primary" style={{ width: '100%' }} disabled={placing} onClick={handlePlaceOrder}>
                    {secondApproval ? 'Confirm again & place order →' : cart.requires_high_value_confirm ? 'Confirm total →' : 'Confirm & place order →'}
                  </button>
                )}
                {cartNotice && <div className="muted" style={{ marginTop: 8 }}>{cartNotice}</div>}
              </div>
            )}
          </div>

          {(() => {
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
                <div className="side-title">↻ Order again</div>
                {picks.length === 0 && <div className="muted">Your favourites will appear here after your first order.</div>}
                {picks.map(p => (
                  <div key={p.id} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 0', borderTop: '1px solid #f1e9e1' }}>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: 14 }}>{p.name}</div>
                      <div className="muted" style={{ fontSize: 12 }}>
                        {p.venue} · ₹{p.price} last time{p.times > 1 ? ` · ordered ${p.times} times` : ''}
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

          <div className="side-card">
            <div className="side-title">♡ Saved preferences</div>
            <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 4 }}>
              {DIET_LABELS[user.diet]} · {user.default_budget ? `₹${user.default_budget} budget` : 'No budget set'}
            </div>
            <div className="muted" style={{ marginBottom: 10 }}>
              {user.allergens.length > 0 ? `Excluding: ${user.allergens.join(', ').replaceAll('_', ' ')}` : 'No allergens selected'}
            </div>
            <div className="muted" style={{ marginBottom: 12 }}>
              Checks use menu labels. Kitchen cross-contact is unknown.
            </div>
            <button className="btn-link" onClick={() => setTab('profile')}>Edit profile</button>
          </div>
        </aside>
      </div>
    </div>
  )
}
