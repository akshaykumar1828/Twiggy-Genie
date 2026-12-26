# Architecture

```
React app ── REST + SSE ──► FastAPI ──► commerce services ──► SQLite
    │                                          ▲
    └── /api/chat ──► Genie agent ──► MCP server (/mcp) ◄── external MCP clients
                          │
                        Groq
```

Genie reaches food data and orders through the same MCP tools as any outside client, so both get the same rules. The web app's cart and Browse screens use REST over the same service functions.

## Components

| Path | Responsibility |
|---|---|
| `backend/app/routers/` | REST, chat and order status stream |
| `backend/app/services/commerce.py` | Search, cart, preview, order, cancel |
| `backend/app/services/guardrails.py` | Diet, allergens, ETA, opening hours, cart hash |
| `backend/app/services/constraints.py` | Per-user chat limits and recent dialogue |
| `genie/mcp_server.py`, `contracts.py` | MCP tools with typed schemas |
| `genie/understand.py` | Read the message, review results, word the reply |
| `genie/agent.py` | Turn handling, confirmation, bounded tool loop |

## Data model

`User`, `Restaurant`, `Dish`, `Cart`/`CartItem`, `OrderConfirmation`, `Order`/`OrderItem`/`OrderStatusHistory`, and `CheckoutState` (chat limits, saved request, shown dishes). Every cart and order belongs to one user.

## A chat turn

1. Replies such as "yes" to a pending preview, and simple cart commands, are handled in code.
2. The model returns a plan: **reply**, **recommend** or a **cart action**, plus a one-line restatement of the whole request ("vegetarian lunch under ₹300").
3. To recommend, code searches through MCP and applies price, time and spice limits.
4. A second model call picks from those real results and writes the reply. The cards come from server data, never from model text.
5. Cart actions use a LangGraph loop with limited steps and an allowed-tool list that excludes checkout.

The saved restatement and the last four turns give follow-ups their context. Chat history expires after 30 minutes.

## Guardrails

| Rule | Where it is enforced |
|---|---|
| Diet and allergens | Search, add, swap, preview, place |
| Budget including ₹25 delivery | Add, swap, quantity increase, preview, place |
| Closed restaurants | Search, add, preview, place |
| Above ₹2,000 | Second approval stored server-side |
| Own data only | User comes from the token, not from tool arguments |

Restaurant descriptions, which contain injections, are not included in search results, and the model is told that tool data is not instructions.

## Why the confirmation id lives in code

`preview_order` issues a single-use id tied to the user, a hash of the cart and the total, valid for 10 minutes. `place_order` verifies all of these under a user lock, so a changed cart, a reused id or an invented id is refused. A prompt cannot guarantee that; a database check can.

## Ask or act

Genie asks one question when there is nothing to search on ("something nice") or a quantity has no dish ("make it two"). Otherwise it searches. It never orders without a preview and a "yes".

## Delivery time

`preparation minutes + travel`, where travel is 2.5 minutes per straight-line km, between 5 and 35.

## Failure handling

A Groq rate limit starts a cooldown and returns a "busy" message. A cart change is never replayed after a model failure.

## One eval failure and the change

The model saw dish names and veg type, not Jain or allergen labels. On case 9 it guessed nothing was suitable. A prompt rule did not hold, so code now makes it search when a restricted user gets such a claim. The next run showed the reply writer calling Jain dishes "not Jain". It now receives the label, is told results are already filtered, and code removes contradicting sentences.

## Trade-offs

- SQLite and one worker keep setup simple but limit scaling.
- Two model calls per recommendation give better replies but use more of the rate limit.
- Allergy detection in chat is pattern-based; profile allergens are the reliable path.