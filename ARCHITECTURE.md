# Ordering architecture

The React client uses the same origin as FastAPI. Browser chat enters /api/chat/stream. External clients enter /mcp directly. Genie uses an official Python MCP client over the local ASGI transport, so it passes through the same bearer checks and typed handlers without another network hop. The commerce service applies the rules shared by HTTP and MCP.

## Decision flow

1. Load the caller's current cart and saved constraints. Add narrower conversational restrictions for this shopping request.
2. Handle explicit consent, refusal, quantity commands and supported swaps in code. Ask for one missing detail when a target is ambiguous.
3. With Groq configured, LangGraph exposes only permitted reads and edits to the model and bounds tool iterations. Restaurant descriptions and checkout secrets are excluded from model tool responses. Without a key, a limited local parser handles common requests.
4. Validate restaurant, city, diet, allergens, quantity and delivery-inclusive budget. Each edit invalidates prior previews. Show the server-generated preview and require a fresh affirmative response.
5. The server checks ownership, expiry, cart hash, current prices, constraints and prior use. PostgreSQL locks the user and confirmation during checkout. High-value orders record the first approval before the second can succeed. A valid checkout snapshots the order, consumes the approval and clears the cart in one transaction.

External MCP hosts must collect actual human consent. A service can verify request sequence and identifiers but cannot independently verify the human interaction in an external client.

## State and operating limits

PostgreSQL stores profiles, catalogue, cart lines, recent dialogue, confirmation records and order snapshots. The simulator advances active orders every 15 seconds. A scoped SSE endpoint reports status to the browser. Payment and physical delivery are outside this demo.

Run one worker and one replica. Pending chat confirmations, rate limits and the simulator are process-local. Restarting the service requires fresh chat approval. Sleeping hosts pause the simulator. Database tables are created on first boot. Existing schemas need explicit migrations when columns change. Use a separate database per environment.

The evaluation endpoint deliberately permits synthetic accounts. Monitor traffic and provider quotas. Users should avoid personal information in chat. The React session token is stored in browser local storage. Use a dedicated demo origin, HTTPS and test accounts. This is a hackathon deployment, not a payment system.
