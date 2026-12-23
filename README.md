# Twiggy Genie

Genie uses FastAPI, LangGraph and Groq with authenticated MCP tools. Checkout requires a separate user response. Delivery status comes from the order simulator.

## Phase 2 verification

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
