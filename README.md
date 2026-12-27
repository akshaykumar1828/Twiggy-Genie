# Twiggy Genie

A food ordering agent for six Indian cities. Order in plain English or Hinglish, in Twiggy's own web chat or from any MCP client, with diet, allergy and budget rules checked by the server.

Live app: https://twiggy-genie-mvlt.onrender.com (free hosting: the first visit can take a minute, and data may reset. Since this runs on the free tier of Render, it may go into sleep when idle, so it can take 1–2 minutes to wake up.)

## Features

- **Accounts:** sign up, log in, and a profile with address, diet (veg, Jain, eggetarian, non-veg), allergens and a default budget.
- **Genie chat:** recommends from real open dishes, asks when the request is vague, and replies in English or Hinglish.
- **Follow-ups:** "make it veg", "something cheaper", "show me 5 options", "add the first one", "no, add the second one".
- **Past orders:** a vague "I'm hungry" gets a suggestion based on what you ordered before, and the sidebar offers "Order again".
- **Diet in chat:** "I am vegetarian" is enforced until you say "I am non veg". "Jain food for my friend" applies to that request only, and your profile is not changed.
- **New chat:** starts a fresh conversation but keeps stated allergies and diet.
- **Safe checkout:** a preview, an explicit "yes", and a second "yes" above ₹2,000.
- **Browse:** search and filters, sort by price or distance, closed restaurants listed last.
- **Cart and orders:** itemised bill with distance, and live status updates.
- **Other AI apps:** the Profile page shows the MCP address and your access token.
- **When the model is busy:** falls back to a basic keyword search.

## Feature status

| Feature | Status | Notes |
|---|---|---|
| Accounts (sign up, log in, profile) | Done | Latitude and longitude typed in the forms are not saved yet |
| Genie chat (English & Hinglish) | Done | Replies can add details the data does not contain, such as portion size |
| Follow-ups ("make it veg", "something cheaper", ordinals) | Done | Resolves references against displayed options |
| Past orders & "Order again" sidebar | Done | Vague "I'm hungry" uses past order history |
| Diet & allergy enforcement in chat | Done | Profile is the reliable setting; clearing the cart forgets chat-only allergies |
| New chat | Done | Starts a fresh conversation while keeping stated allergies and diet |
| Safe checkout (preview + confirmation) | Done | Explicit "yes", plus a second "yes" above ₹2,000; approvals held in memory |
| Browse, filters, sort & live order status | Done | Closed restaurants listed last; straight-line distance; simulated delivery |
| MCP server (`/mcp`, Streamable HTTP) | Done | Profile page token is your sign-in token; cannot be revoked separately |
| Model fallback | Done | Falls back to basic keyword search when Groq is unavailable |

## Stack

Python 3.12, FastAPI, SQLAlchemy, SQLite, MCP Python SDK, LangGraph, Groq (`openai/gpt-oss-120b`), React with TypeScript and Vite.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
```

### Environment variables (`.env.example`)

| Variable | Value |
|---|---|
| `SECRET_KEY` | 32 characters or more |
| `GROQ_API_KEY` | your Groq key |
| `GROQ_MODEL` | `openai/gpt-oss-120b` |
| `PUBLIC_ORIGIN` | the site's address when deployed, so outside MCP clients are accepted |

Put `dishes.json`, `restaurants.json` and `intents.json` in `data/`, then load 120 restaurants and 3,000 dishes:

```bash
python load_data.py
```

## Run

```bash
python -m uvicorn backend.app.main:app --port 8080
cd frontend && npm install && npm run dev      # http://localhost:5173
```

Run a single server worker: pending chat approvals are held in memory.

`ENFORCE_HOURS=0` (set in the shell) turns off the opening-hours clock check. Restaurants with `is_open: false` still refuse orders.

## Test logins & token

### Demo account

| Email | Password |
|---|---|
| `demo@gmail.com` | `1234567` |

### Eval / MCP test token

```bash
curl -X POST http://localhost:8080/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}'
```

The returned `token` is the MCP bearer token. Signed-in users can also copy theirs from the Profile page.

## MCP server

Endpoint `http://localhost:8080/mcp`, Streamable HTTP, `Authorization: Bearer <token>`.

| Tool | Purpose |
|---|---|
| `search_restaurants`, `get_menu` | Find dishes allowed for this user |
| `add_to_cart`, `update_cart_item`, `replace_cart_item`, `clear_cart`, `view_cart` | Manage the cart |
| `preview_order` | Check the cart and issue a confirmation id |
| `place_order` | Order with that id |
| `track_order`, `cancel_order`, `order_history` | Follow and manage orders |

Try it with `npx @modelcontextprotocol/inspector`. Checked there by hand: search, add to cart, a fake confirmation id (refused), preview, place order, and tracking to `PREPARING`.

## Tests and evaluation

```bash
python -m pytest tests
python -m scripts.run_eval
```

The evaluation runs 25 of the 40 sample intents through the real chat API and Groq, on a temporary database, with users at the city centre and the clock check off.

| Metric | Result |
|---|---|
| Automatic passes | 16/25 (9 needed manual reading) |
| Success after manual reading | 24/25 |
| Violations in dishes shown or added to cart | 0 |
| Average tool calls | 4.5 |
| Average latency | 1.7 s |
| Average tokens (in / out) | 2108 / 320 |
| Estimated cost | $0.0127 total, $0.00051 per case (at $0.15 / $0.60 per million tokens) |

- **Miss, case 5** (10 paneer biryanis, budget ₹400): no paneer biryani in Pune fits the budget, so the ₹2,000 confirmation is never reached. Genie refuses on budget instead.
- A clear "nothing found" or a safe alternative counts as success where the data has no match or the request conflicts with an allergy.

## AI usage log

- **ChatGPT:** used to build the initial project layout and structure.
- **Claude:** used to add and refine features against project requirements based on my own ideas, suggestions, and filtering decisions.
- **Gemini:** used for minor assistance and documentation cleanup (including combining and organizing this `README.md`).

## Known limitations

- A diet stated in chat ("I am vegetarian") stays enforced until the user says otherwise ("I am non veg"). Other phrasings may be missed, so the profile is the reliable setting.
- Clearing the cart forgets allergies mentioned only in chat.
- Replies can add details the data does not contain, such as portion size.
- When Groq is unavailable, Genie falls back to basic keyword matches.
- The Profile page token is your sign-in token; it cannot be revoked separately.
- The evaluation figures were measured before the last chat fixes.
- Latitude and longitude typed in the forms are not saved yet.
- Distance is straight-line, and delivery is simulated.
