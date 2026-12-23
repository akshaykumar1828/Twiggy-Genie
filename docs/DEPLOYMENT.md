# Deployment and judge walkthrough

## Publish the tested revision

1. Push the patch branch and open a pull request to main. Review the Verify Twiggy Genie workflow. It builds the Docker image and exercises the application with disposable PostgreSQL 16. It uses no provider key. Keep the repo public and disable paid overages.
2. Merge only once the checks pass. Use a separate free Neon database for this version. Keep the original app and its database intact. Copy the PostgreSQL connection URI with TLS enabled into your hosting secret settings. Never put credentials in the repository or the frontend.
3. In Render create a Blueprint from this repository and main using render.yaml. Review the resources before applying. It requests one free web service and no managed database. If the free plan is unavailable or a charge is shown, stop. Use a unique service name if prompted. Enter DATABASE_URL and your private GROQ_API_KEY using a free account with billing disabled. Render generates SECRET_KEY. Use a tool-capable GROQ_MODEL available to your account.
4. For a keyless demonstration, create a free Docker web service manually instead. Use the root Dockerfile, health path /healthz, DATABASE_URL and a random private SECRET_KEY of at least 32 characters. Omit GROQ_API_KEY. This uses limited local language support. No live model evaluation is implied.
5. The entrypoint uses the service's external URL for origin validation. For a custom domain set PUBLIC_ORIGIN to its exact HTTPS origin. Keep COOKIE_SECURE=true and omit DEV_ORIGIN. Use one worker. Automatic deployments are off in the Blueprint. Deploy the latest main commit manually after future merges.
6. Open the assigned URL, check /healthz, register and verify the catalogue. Run the smoke check below from your activated Python environment. Publish the verified web and MCP URLs in your submission. Never publish the evaluation token.

```bash
# Set BASE to the exact service origin first, without a trailing slash.
curl -fsS "$BASE/healthz"
python scripts/smoke.py "$BASE"
```

For the original challenge dataset the image build requires access to the provided archive. If it fails, check the availability and checksum of the original file. Do not disable verification. For startup failures, check DATABASE_URL, TLS, available memory and seed logs. On 403 or 421 check the public origin and hostname. Do not paste secret values into issue reports.

## Judge demo

- Start with a Bengaluru vegetarian account excluding peanuts and a ₹500 budget. Request a spicy meal within 30 minutes. Inspect the trace, ETA and cart total.
- Try “make it two” and “make it less spicy”. Show how a safe refusal preserves the cart. Review the total before saying yes. Track the simulated order in chat.
- Replay “yes” to show that another order needs a new preview. Use the isolated tests for high-value consent and cross-user access. Run scripts/race_check.py only on a disposable local PostgreSQL stack as it submits a simulated purchase.
- Show the Inspector tool schemas and the evaluation report. Discuss the case 5 budget conflict, the venue clarification fix and the difference between local and provider-backed results.
- Verify Groq separately with the README command only when the account has sufficient free quota. Check the live provider run for errors and constraint violations before citing any model metrics.

## Submission checklist

Public repository created after brief unlock, working HTTPS URL, /mcp URL, /api/eval/token example, architecture, reproducible evaluation results, short demo recording, and no secrets in screenshots. Check the event's AI-assistance disclosure rules before submission.
