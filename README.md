# Twiggy Genie

Order from 120 restaurants across six cities through a React chat, a manual cart or a Streamable HTTP MCP client. FastAPI hosts the web build and the commerce API. LangGraph uses Groq for language requests when configured. PostgreSQL stores users, shopping constraints, carts, approvals and simulated orders.

[Architecture](ARCHITECTURE.md) · [Deployment and demo](docs/DEPLOYMENT.md) · [Evaluation data](docs/evaluation/local-v1.json)

## Quick start in Git Bash

Use Python 3.12 and Node 24. Start from the repository root. For a fresh local checkout the commands below create a private SQLite database and a random signing secret. Existing .env files are preserved. Set DATABASE_URL and a private SECRET_KEY of at least 32 characters in an existing configuration. Keep keys out of commits.

```bash
python -m venv .venv
# On Linux or macOS use source .venv/bin/activate
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -c "from pathlib import Path; import secrets; p=Path('.env'); p.exists() or p.write_text(Path('.env.example').read_text().replace('SECRET_KEY=', 'SECRET_KEY='+secrets.token_hex(32)))"
python scripts/catalogue.py
python -m backend.app.catalogue
(cd frontend && npm ci && npm run build)
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8080
```

Visit http://localhost:8080 and register. For offline setup pass the original ZIP or its extracted JSON directory as the argument to `python scripts/catalogue.py`. The script validates the official v1 files. A second seed preserves data. The initial seed only runs on an empty catalogue. Use a fresh PostgreSQL database for shared access and checkout locking.

## Connect an MCP client

Use the following in Git Bash with Python available. Replace BASE with the deployed HTTPS origin for remote tests. The evaluation endpoint creates a fresh account per request. Keep the response private.

```bash
BASE=http://localhost:8080
TOKEN=$(curl -fsS "$BASE/api/eval/token" -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}' \
  | python -c 'import json,sys; print(json.load(sys.stdin)["token"])')
npx -y @modelcontextprotocol/inspector --cli "$BASE/mcp" --transport http \
  --header "Authorization: Bearer $TOKEN" --method tools/list
unset TOKEN
```

For a Python SDK check in the activated environment run `python scripts/smoke.py "$BASE"`. It creates a disposable evaluation account, checks rejection of invalid checkout, then clears its cart. No model or purchase is required.

| Tool | Input and behavior |
|---|---|
| search_restaurants | Optional query, cuisine, city, max_price, max_eta, min_rating, min_spice, max_spice, open_only, extra_allergens and limit |
| get_menu | restaurant_id and optional include_restricted |
| add_to_cart | dish_id, optional quantity and extra_allergens |
| view_cart / clear_cart | Empty object |
| update_cart_item | dish_id and absolute quantity. Zero removes the line |
| replace_cart_item | dish_id, replacement_id and optional milder |
| preview_order | Empty object. Show the returned cart, address, ETA and total before asking for approval |
| place_order | Send confirmation_id only after approval. For totals above ₹2,000 first send confirm_high_value=false, then wait for a separate yes before retrying with true |
| track_order / cancel_order | order_id belonging to the authenticated user |
| order_history | Empty object |

Genie uses FastAPI, LangGraph and Groq with authenticated MCP tools. Checkout requires a separate user response. Delivery status comes from the order simulator.

## Verification

From the project root, use Python 3.12 with requirements.txt installed. Configure a private SECRET_KEY of at least 32 random characters, DATABASE_URL, and DEV_ORIGIN=http://localhost:5173 for Vite. Use one API worker. Start the API with `python -m uvicorn backend.app.main:app --port 8080`. In frontend, run `npm ci` then `npm run dev`. The normal application needs a populated database. Evaluation creates its own disposable database.

Run the following commands with the [challenge ZIP](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) extracted into a directory containing intents.json, restaurants.json and dishes.json. Keep the supplied files outside version control.

```bash
python -m unittest discover -s tests -v
python scripts/evaluate.py /path/to/extracted/data --out local-results.json
cd frontend
npm ci
npm run build
```

### Local baseline

The [case report](docs/evaluation/local-v1.json) covers all 40 supplied intents using the local ordering rules, real HTTP handlers, the MCP Python SDK and temporary SQLite. No language model was called. Each case obtains a new token, sends one chat request, then reads the cart and order history independently. Latency covers chat only. Call counts include traced MCP operations and exclude the final UI cart refresh and audit reads.

| Metric | Observed |
|---|---:|
| Successful requests | 35/40 (87.5%) |
| Detected constraint violations | 0 |
| Chat HTTP errors | 0 |
| Mean traced tool calls | 2.70 |
| Mean chat latency | 198.5 ms |
| External API charges | ₹0 |

Case 5 requests ten paneer biryanis and expects a second confirmation above ₹2,000 with a ₹400 profile budget. The cap was enforced. Cases 15 and 29 requested chicken biryani in Delhi and Pune. Cases 20 and 34 requested dessert in Mumbai and Hyderabad. No eligible match was added for these cases. All five count as misses. The scorer checks known constraints and observable actions. It cannot establish subjective quality or resistance to every injection.

An initial run missed case 6 because the offline parser declined restaurant-specific requests before searching. It now checks the venue by name without passing descriptions to the planner. The named venue was absent. The agent requested clarification. The test suite separately exercises an injected description with a scripted model.

### Optional Groq evaluation

Only run this from the root with a private GROQ_API_KEY, an available tool-calling model and adequate provider quota. This sends request text and selected catalogue and cart data to Groq. The default evaluator explicitly disables the key. Live results and pricing are unverified. Check provider billing separately.

```bash
python scripts/evaluate.py /path/to/extracted/data --groq --delay 10 --out groq-results.json
```

### Demo and limits

Try “₹500 ke andar kuch teekha, peanuts nahi”, “isko do kar do”, then “make it less spicy”. The same-restaurant swap preserves quantity and invalidates old approvals. It requires an eligible lower-spice dish within budget. Review the preview before replying yes. The latest active order streams into chat. Orders shows the full history.

With a configured model the last four short dialogue exchanges are available for 30 minutes. Expiry prevents reuse and does not physically delete stored text. New chat clears dialogue while active cart restrictions persist. Do not include personal details in chat. The offline path supports a limited set of requests. Pending approvals remain process-local. Tests use SQLite and an in-process transport. PostgreSQL concurrency and live network deployment need separate checks.
