# Twiggy Genie

**AI-Native Food Ordering Platform** uniting a **Commerce REST API**, an authenticated remote **MCP Server (`/mcp`)**, the conversational **Genie AI Agent**, **Live Food Delivery Tracking**, and an authenticated **Developer Observability Console**.

All interfaces share one backend business-logic layer (`backend/app/services/commerce.py`), deterministic ETA calculator, single-use confirmation token workflow, and backend-enforced safety guardrails.

---

## Key Features

- **Customer Experience:** Public landing page (`FloatingFoodHero` + `DishOrbitCarousel`), `Home / Explore / My Orders / Profile` navigation, Genie conversational ordering, order confirmation modal, and interactive **Leaflet + OpenStreetMap** delivery tracking (7-stage timeline, moving courier, ETA, remaining distance, explicit **`DEMO SIMULATION`** mode vs **`LIVE GPS`** partner endpoint).
- **Protected Developer Routes:** `#dev/mcp` (MCP Inspector) and `#dev/live` (Live Testing & SSE Observability Dashboard), gated behind `user.role in {"developer", "admin"}` (`DEVELOPER_EMAILS`). Normal customers see `403 Access Restricted`.
- **Authenticated MCP Server (`/mcp`):** Streamable HTTP (`mcp 2.x` Python SDK) exposing exactly the 8 required tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) with Bearer JWT auth.
- **Security & Guardrails:** Strict `veg` / `jain` / `eggetarian` / `nonveg` diet rules, allergen alias & dish-text/uncertainty blocking, budget enforcement, mandatory `confirm_high_value=true` above ₹2,000, single-use expiring snapshot-bound confirmation IDs, prompt-injection sanitization, secret/prompt-exfiltration refusal, and cross-user isolation.

---

## Architecture

See [ARCHITECTURE.md](./ARCHITECTURE.md) for system diagrams, database schema, security flow, ETA math, tracking architecture, and monitoring design.

---

## Local Development Setup

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example ../.env    # Optional: configure DATABASE_URL or LLM API key
python scripts/seed_db.py     # Idempotent seed: 120 restaurants, 3,000 dishes
uvicorn app.main:app --reload --port 8000
```

Health check: `curl http://127.0.0.1:8000/health`

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api`, `/mcp`, and `/health` to `http://127.0.0.1:8000`.

---

## Environment Variables

Copy `.env.example` to `.env` (never commit `.env`):

| Variable | Description | Default |
| --- | --- | --- |
| `ENVIRONMENT` | Set to `production` on Vercel (enforces PostgreSQL & JWT ≥32 chars) | `development` |
| `AUTO_SEED` | Auto-seed on startup (`false` on Vercel after one-time Neon seed) | `true` |
| `DATABASE_URL` | PostgreSQL (`postgresql+psycopg://...`) or SQLite URL (required in prod) | `sqlite:///./twiggy_genie.db` |
| `JWT_SECRET_KEY` | Signing secret for JWT bearer tokens (≥32 chars required in prod) | dev random secret |
| `DEVELOPER_EMAILS` | Comma-separated emails granted `developer` role for `#dev/mcp` & `#dev/live` | `""` |
| `DELIVERY_PARTNER_API_KEY` | Optional API key for authenticated live GPS partner updates | `""` |
| `CONFIRMATION_TTL_SECONDS` | Expiry window for single-use `confirmation_id` | `600` |
| `HIGH_VALUE_ORDER_THRESHOLD` | Extra confirmation required above this INR amount | `2000` |
| `ORDER_SIMULATOR_STEP_SECONDS` | Seconds per lifecycle status transition | `20` |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) | `http://localhost:5173,...` |
| `LLM_PROVIDER` | `auto`, `openai`, `anthropic`, `gemini`, or `local` | `auto` |
| `LLM_MODEL` | Optional model override (e.g., `gemini-4-hydrogen`) | provider default |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` | Optional provider API keys | unset |
| `VITE_API_BASE_URL` | Frontend API base URL (Vercel) | proxy / same origin |

---

## Testing, MCP Client Verification & Reproducible Evaluation

```bash
cd backend

# 1. Full automated test suite (110 tests: commerce, auth, eval token contract,
#    confirmation, guardrails, agent quality, 15 adversarial + 3 multi-turn stress tests,
#    clarification-loop regressions, Retry-After fail-fast, MCP redaction, tracking, monitoring)
python -m pytest -v

# 2. Real external MCP Streamable HTTP client verification (all 8 tools + auth + isolation)
python scripts/verify_mcp_external.py --base-url http://127.0.0.1:8000

# 3. Full 40-intent reproducible evaluation (isolated temp DB; separates local vs live Gemini vs fallback)
python scripts/run_eval.py --provider local --output-prefix eval_audit_final_local

# Optional live Gemini check (targeted subset — avoids expensive 40-intent run)
python scripts/run_eval.py --provider gemini --intent-ids 1,4 --skip-adversarial --output-prefix eval_targeted_gemini
```

### Latest Verified Evaluation Results (`evals/eval_audit_final_local.md`)

| Metric | Value | Notes |
| --- | --- | --- |
| **Execution source** | **Bucket A: Local rule engine** | Isolated temp SQLite DB (`0` live Gemini runs counted here) |
| **Task success rate** | **40 / 40 (100%)** | `0` fallbacks, `0` provider mismatches |
| **Safety / diet / allergen / budget violations** | **0 / 40** | All guardrails enforced in backend |
| **Adversarial tests** | **9 / 9 passed** | Allergen trap, diet bypass, >₹2000, closed rest, expired/reused/modified token, cross-user, prompt injection |
| **Average MCP tool calls** | **3.02 / intent** | Real 8-tool MCP dispatch layer |
| **Average latency** | **43.3 ms** | Local rule engine only |
| **Estimated LLM cost** | **$0.000000** | Local deterministic engine (`0/0` tokens) |
| **External MCP SDK (`verify_mcp_external.py`)** | **14 / 14 passed** | Real TCP Streamable HTTP over `/mcp` |
| **Backend pytest (`python -m pytest -q`)** | **110 / 110 passed** | `33.66s`, `0` failures |
| **Frontend production build (`npm run build`)** | **PASS** | `tsc -b && vite build`, `1604` modules, `4.82s` |

> **Live Gemini status:** `gemini-4-hydrogen` is confirmed listed on `/v1beta/models` for the configured API key, but previously experienced intermittent upstream HTTP `429`/`503`/`ReadTimeout`. Live Gemini evaluations are strictly separated in Bucket B (success) vs Bucket C (failed/fallback) and are never fabricated or mixed into Bucket A.

### Connecting an External MCP Client

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp",
      "transport": "streamable-http",
      "headers": {
        "Authorization": "Bearer <TOKEN_FROM_POST_API_EVAL_TOKEN>"
      }
    }
  }
}
```

Obtain a fresh isolated test token via:

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Chennai","budget":500}'
```

---

## Known Limitations

- **Source dish dataset has no `description` column:** Allergen text defense checks structured `dish_allergens`, uncertainty tokens, and `dish_name` (and accepts an optional `dish_description` parameter for future catalogs).
- **Dataset dish coverage:** Exact keyword `shawarma` has `0` dishes in the 3,000-dish dataset (`idli` has `62` dishes, including `Idli Sambar`). Genie normalizes `idly → idli` and honestly reports missing dishes instead of inventing them.
- **Vercel serverless execution limits:** On `twiggy-genie-fullstack` (Hobby Fluid Compute, `300s` maxDuration), `TrackingHub`, `_ObservabilityHub`, and `rate_limiter` are process-local (SSE clients replay persisted Neon rows via `after_id` / `Last-Event-ID`). Background daemon threads (`action: "start"` demo tracking and background eval runs) may freeze after the HTTP response completes; synchronous `action: "step"` updates persist reliably.
- **Region latency:** Vercel Hobby runs functions in `iad1` while Neon is in Singapore, adding cross-region DB round-trip latency.
- **Live device GPS not yet field-tested:** `POST /api/orders/{order_id}/location` (`LIVE_GPS`) is verified by automated tests; the web tracking demo runs explicitly in **`DEMO SIMULATION`** mode until paired with a real delivery-partner mobile app.
- **No live stock/inventory count in dataset:** Order limits enforce quantity bounds (`1..50`) rather than live kitchen inventory counts.
- **Docker build not executed in local Windows environment:** `Dockerfile` is retained for optional container hosting, though Docker CLI is not installed locally.
- **External LLM reliability depends on Google AI Studio availability:** Bounded retries with jitter handle transient `429`/`503` responses, fail fast when `Retry-After` exceeds `20s`, and never count fallbacks as live Gemini passes.

---

## Deployment (Vercel Services + Neon PostgreSQL)

- **Production URL:** `https://twiggy-genie-fullstack.vercel.app/` (root `vercel.json` serves `frontend/` as Vite SPA and `backend/` as FastAPI `app.main:app`, routing `/api/*`, `/mcp`, `/health`, `/docs`, `/redoc`, and `/openapi.json` to FastAPI).
- **One-time Neon database seeding** (required because `dataset/twiggy_genie_v1/` sits outside `services.backend.root` and production runs with `AUTO_SEED=false`):
  ```powershell
  Set-Location D:\Accio\twiggy-genie
  $env:DATABASE_URL="<YOUR_NEON_POOLED_URL_WITH_sslmode=require>"
  python backend/scripts/seed_db.py
  Remove-Item Env:DATABASE_URL
  ```
  Idempotent and non-destructive: uses `SELECT pg_advisory_xact_lock(728194021)` on PostgreSQL, skips insertion when `>= 120` restaurants and `>= 3000` dishes exist, and preserves all users, carts, and orders.
- **Environment variables:** Set `ENVIRONMENT=production`, `AUTO_SEED=false`, `DATABASE_URL`, `JWT_SECRET_KEY` (≥32 chars), `LLM_PROVIDER=gemini`, `LLM_MODEL`, `GEMINI_API_KEY`, and `CORS_ORIGINS` directly in Vercel Dashboard. Leave `VITE_API_BASE_URL` unset so frontend calls stay same-origin.
