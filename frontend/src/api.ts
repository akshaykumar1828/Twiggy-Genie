export interface User {
  id: string
  email: string
  name: string
  city: string
  address: string
  diet: 'veg' | 'jain' | 'eggetarian' | 'nonveg'
  allergens: string[]
  default_budget: number
}

export interface CartItem {
  dish_id: string
  name: string
  veg_type: string
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  unit_price: number
  quantity: number
  line_total: number
}

export interface Cart {
  restaurant_id: string | null
  restaurant_name: string | null
  is_open: boolean
  items: CartItem[]
  subtotal: number
  delivery_fee: number
  total: number
  eta_minutes: number
  requires_high_value_confirm: boolean
}

export interface Suggestion {
  id: string
  name: string
  restaurant: string
  price: number
  rating: number
  eta_minutes: number
  spice_level: number
  veg_type: string
  allergens: string[]
}

export interface ToolCall {
  tool: string
  args: Record<string, unknown>
  result: unknown
}

export interface Order {
  order_id: string
  restaurant_id: string
  restaurant_name: string
  status: string
  subtotal: number
  delivery_fee: number
  total: number
  eta_minutes: number
  delivery_address: string
  created_at: string
  items: { dish_id: string; name: string; unit_price: number; quantity: number; line_total: number }[]
  history: { status: string; note: string; timestamp: string }[]
}

const TOKEN_KEY = 'twiggy_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  }
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(path, { ...options, headers })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    const msg =
      typeof err.detail === 'string'
        ? err.detail
        : err.detail?.message || JSON.stringify(err.detail || err)
    throw new Error(msg)
  }
  return res.json()
}

export async function streamChat(
  message: string,
  handlers: {
    onTool: (tc: ToolCall) => void
    onCart: (cart: Cart) => void
    onReply: (reply: string, suggestions: Suggestion[]) => void
    onError: (msg: string) => void
    onDone: () => void
  }
) {
  const token = getToken()
  const res = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message }),
  })
  if (!res.ok || !res.body) {
    handlers.onError(`Chat failed (${res.status})`)
    return
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''

    for (const part of parts) {
      const eventMatch = part.match(/^event:\s*(.+)$/m)
      const dataMatch = part.match(/^data:\s*(.+)$/m)
      if (!eventMatch || !dataMatch) continue
      const ev = eventMatch[1].trim()
      const data = JSON.parse(dataMatch[1])
      if (ev === 'tool') handlers.onTool(data)
      else if (ev === 'cart') handlers.onCart(data)
      else if (ev === 'reply') handlers.onReply(data.reply, data.suggestions ?? [])
      else if (ev === 'error') handlers.onError(data.message)
      else if (ev === 'done') handlers.onDone()
    }
  }
}
export async function followOrder(id: string, signal: AbortSignal, onStatus: (status: string) => void) {
  const token = getToken()
  const response = await fetch(`/api/orders/${encodeURIComponent(id)}/stream`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    signal,
  })
  if (!response.ok || !response.body) throw new Error('Status stream unavailable')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) throw new Error('Status stream closed')
      buffer += value
      const events = buffer.split(/\r?\n\r?\n/)
      buffer = events.pop() || ''
      for (const event of events) {
        const data = JSON.parse(event.match(/^data: *(.*)$/m)?.[1] || '{}')
        if (data.order_id !== id || !data.status) throw new Error('Unexpected order event')
        onStatus(data.status)
        if (['DELIVERED', 'CANCELLED'].includes(data.status)) return
      }
    }
  } finally {
    await reader.cancel()
  }
}
