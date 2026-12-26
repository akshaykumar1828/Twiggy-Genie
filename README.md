# Twiggy Genie

A food ordering agent for six Indian cities. Order in plain English or Hinglish, in Twiggy's own web chat or from any MCP client, with diet, allergy and budget rules checked by the server.

Live app: _add URL after deploying_

## Features

- **Accounts:** sign up, log in, and a profile with address, diet (veg, Jain, eggetarian, non-veg), allergens and a default budget.
- **Genie chat:** recommends from real open dishes, asks a question when the request is vague, follows up ("make it veg", "something cheaper") and shows its tool calls.
- **Safe checkout:** a preview, an explicit "yes", and a second "yes" above ₹2,000.
- **Browse:** search and filters, sort by price or distance, closed restaurants listed last.
- **Cart and orders:** itemised bill with distance, order again, and live status updates.

## Stack

Python 3.12, FastAPI, SQLAlchemy, SQLite, MCP Python SDK, LangGraph, Groq (`openai/gpt-oss-120b`), React with TypeScript and Vite.

## Setup

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp
```

| Variable | Value |
|---|---|
| `SECRET_KEY` | 32 characters or more |
| `GROQ_API_KEY` | your Groq key |
| `GROQ_MODEL` | `openai/gpt-oss-120b` |

Put `dishes.json`, `restaurants.json` and `intents.json` in `data/`, then load 120 restaurants and 3,000 dishes:

```
python load_data.py
```

## Run

```
python -m uvicorn backend.app.main:app --port 8080
cd frontend && npm install && npm run dev      # http://localhost:5173
```

Run a single server worker: pending chat approvals are held in memory.

`ENFORCE_HOURS=0` (set in the shell) turns off the opening-hours clock check. Restaurants with `is_open: false` still refuse orders.

## Test token

```
curl -X POST http://localhost:8080/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}'
```

The returned `token` is the MCP bearer token.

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

```
python -m pytest tests
python -m scripts.run_eval
```

The evaluation runs 25 of the 40 sample intents through the real chat API and Groq, on a temporary database, with users at the city centre and the clock check off.

| Metric | Result |
|---|---|
| Automatic passes | 16/25 (9 needed manual reading) |
| Success after manual reading | 24/25 |
| Violations in dishes shown or added to cart | 0 |
| Average tool calls | 4.2 |
| Average latency | 1.4 s |
| Average tokens (in / out) | 2379 / 354 |
| Estimated cost | $0.0142 total, $0.00057 per case (at $0.15 / $0.60 per million tokens) |

- **Miss, case 5** (10 paneer biryanis, budget ₹400): no paneer biryani in Pune fits the budget, so the ₹2,000 confirmation is never reached, and the reply is too generic.
- **Case 9** (Jain, gluten free) gave wrong replies in earlier runs. It was rerun alone after the fix; the other 24 results come from the run before that last change.
- A clear "nothing found" counts as success where the data has no match (soy-free Chinese, Spice House 7, Mumbai dessert).

## Known limitations

- "I am vegetarian" typed by a non-vegetarian user relies on the model, not a stored server rule.
- "My friend is Jain" also sets the speaker's account to Jain.
- Clearing the cart forgets allergies mentioned only in chat.
- Replies can add details the data does not contain, such as portion size.
- Without Groq, recommendations are unavailable.
- Latitude and longitude typed in the forms are not saved yet.
- Distance is straight-line, and delivery is simulated.