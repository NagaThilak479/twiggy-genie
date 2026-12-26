# Twiggy Genie

**Live Production App:** https://twiggy-genie-fullstack.vercel.app/  
**Health:** https://twiggy-genie-fullstack.vercel.app/health · **API Docs:** https://twiggy-genie-fullstack.vercel.app/docs · **MCP Endpoint:** `https://twiggy-genie-fullstack.vercel.app/mcp`

An AI-native food ordering platform combining a **FastAPI Commerce REST API**, an authenticated **Streamable HTTP MCP Server (`/mcp`)**, the **Genie conversational ordering agent**, **OpenFreeMap + Leaflet delivery tracking** (with OpenStreetMap fallback), and a **Developer Observability Console** — deployed on Vercel Services (`sin1` Singapore) with Neon PostgreSQL (`sin1`).

All clients (web UI, Genie AI agent, deterministic local rule-engine fallback, and external MCP clients) go through one shared commerce service (`backend/app/services/commerce.py`) and Python safety checks (`backend/app/guardrails/safety.py`).

---

## Local Setup

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example ../.env    # Edit locally; NEVER commit .env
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

## Environment Variables (`.env.example`)

Copy `.env.example` to `.env` locally (never commit `.env`). These are the variables currently defined in `.env.example`:

| Variable | Purpose | Value in `.env.example` |
| --- | --- | --- |
| `DATABASE_URL` | PostgreSQL (`postgresql+psycopg://...`) or SQLite URL | `sqlite:///./twiggy_genie.db` |
| `JWT_SECRET_KEY` | Signing secret for JWT tokens (≥32 chars required in prod) | `change-this-to-a-long-random-secret-key` |
| `JWT_ALGORITHM` | JWT signing algorithm | `HS256` |
| `JWT_EXPIRE_MINUTES` | JWT lifetime in minutes | `1440` |
| `CONFIRMATION_TTL_SECONDS` | Expiry window for single-use `confirmation_id` | `600` |
| `HIGH_VALUE_ORDER_THRESHOLD` | Extra confirmation required above this INR total | `2000` |
| `ORDER_SIMULATOR_STEP_SECONDS` | Seconds per order lifecycle transition | `20` |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000` |
| `DATASET_DIR` | Dataset path relative to `backend/` | `../dataset/twiggy_genie_v1` |
| `LLM_PROVIDER` | `auto`, `openai`, `anthropic`, `gemini`, or `local` | `auto` |
| `LLM_MODEL` | Optional model override (e.g., `gemini-flash-lite-latest`) | empty |
| `OPENAI_API_KEY` | Optional OpenAI key | empty |
| `ANTHROPIC_API_KEY` | Optional Anthropic key | empty |
| `GEMINI_API_KEY` | Google AI Studio key for live Gemini tool calling | empty |
| `VITE_API_BASE_URL` | Frontend API base URL (leave unset on shared Vercel domain) | `http://localhost:8000` |

### Additional Optional Settings (`backend/app/config.py`)

Supported by `Settings` in `backend/app/config.py` but not currently listed in `.env.example`:

| Variable | Purpose | Default |
| --- | --- | --- |
| `ENVIRONMENT` | Set to `production` on Vercel (requires PostgreSQL & `JWT_SECRET_KEY` ≥32 chars) | `development` |
| `AUTO_SEED` | Auto-seed on startup (`false` on Vercel after one-time Neon seed) | `true` |
| `LLM_FALLBACK_MODELS` | Comma-separated Gemini failover models | `gemini-flash-lite-latest,gemini-3.5-flash-lite` |
| `DELIVERY_PARTNER_API_KEY` | Optional API key (`X-Delivery-Api-Key`) for live GPS partner updates | `""` |
| `DELIVERY_FEE_FLAT` / `DELIVERY_FREE_ABOVE` / `TAX_RATE` | Order pricing rules (INR flat fee, free threshold, GST rate) | `35.0` / `500.0` / `0.05` |
| `MAX_REQUEST_BODY_BYTES` | Max HTTP request payload size | `1048576` (1 MB) |
| `RATE_LIMIT_ENABLED` | Enable per-process rate limiting | `true` |
| `RATE_LIMIT_AUTH_PER_MINUTE` / `RATE_LIMIT_AGENT_PER_MINUTE` / `RATE_LIMIT_ORDERS_PER_MINUTE` | Per-minute rate limits | `60` / `30` / `40` |
| `DEVELOPER_EMAILS` | **Unused** legacy setting (see **Developer Access** below) | `""` |

### Recommended Vercel Env Vars for Live Gemini

Set these in **Vercel Dashboard → Project → Settings → Environment Variables**:

- `LLM_PROVIDER=gemini`
- `LLM_MODEL=gemini-flash-lite-latest`
- `LLM_FALLBACK_MODELS=gemini-3.5-flash-lite`
- `GEMINI_API_KEY=<your Google AI Studio key>`

Note: Google AI Studio free tier supports interactive demo chat on `gemini-flash-lite-latest`, but bursting consecutive requests triggers upstream `HTTP 429` rate limits (see saved eval results below).

---

## Test Logins, Developer Access & External MCP

No hardcoded production passwords are stored in this repository. Use any of these supported flows:

1. **Quick Start (UI):** Open https://twiggy-genie-fullstack.vercel.app/, click **Start Ordering**, stay on the default **Quick Start** tab (*"No password needed. Pick your preferences and start ordering."*), pick city/diet/**Allergies**/budget, and click **Start ordering**. This calls `POST /api/eval/token` to create a fresh isolated user.
2. **Standard Account:** Switch to **Create Account** to register your own account, or **Sign In** with one you registered.
3. **Developer Access (`#dev/mcp`, `#dev/live`, `POST /api/monitoring/runs/start`):**
   - Self-elevation via `DEVELOPER_EMAILS` on register/login was **removed** (`aeccd57`). Although `developer_emails` still exists in `backend/app/config.py`, `backend/app/routers/auth.py` does not read it — every newly registered account is created with `role="customer"`.
   - `POST /api/monitoring/runs/start` enforces `current_user.role in {"developer", "admin"}` (`403` for customers), and the frontend gates `#dev/mcp` and `#dev/live` on the same roles (`403 · Developer Access Required`).
   - To grant developer access, promote an existing account directly in the database:
     ```sql
     UPDATE users SET role = 'developer' WHERE email = 'your-dev-account@example.com';
     ```
4. **Evaluator Bearer Token (`curl`):**

```bash
curl -X POST https://twiggy-genie-fullstack.vercel.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Chennai","budget":500}'
```

5. **MCP Client Config (`/mcp`, Streamable HTTP):**

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-fullstack.vercel.app/mcp",
      "transport": "streamable-http",
      "headers": {
        "Authorization": "Bearer <TOKEN_FROM_POST_API_EVAL_TOKEN>"
      }
    }
  }
}
```

Quick tool discovery check:

```bash
curl -X POST https://twiggy-genie-fullstack.vercel.app/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "Authorization: Bearer <TOKEN>" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

---

## Feature Status & Known Limits

| Feature | Status | Known Limits / Notes |
| --- | --- | --- |
| Commerce API (`/api/*`) + 8 MCP tools (`/mcp`) | Working | `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` |
| Safety checks (diet, allergens, budget, >₹2,000 gate) | Working | Checked in Python across REST, MCP, Genie agent, and LLM paths; allergens capped at `32` (`<=64` chars), exclusions at `20` (`<=40` chars) |
| Chat-stated allergy persistence & recall (EN + Hinglish) | Working | Saved into `user.allergens`; dairy terms (`paneer`, `curd`, `dahi`, `malai`, `ghee`, `butter`, `doodh`) mapped to `dairy`; recall answers directly from `user.allergens` |
| Jain hard filtering & reply price grounding | Working (`8d26a15`) | Jain requests filter to `jain_friendly` dishes even on `nonveg` profiles; `_ground_reply_prices()` keeps dish prices matching tool results |
| General dish exclusion filter | Working | Blocks `no X`, `without X`, `X nahi chahiye`, `bina X` across search, menu, cart, preview, and placement |
| Multi-item orders, named qty updates & group portions | Working | Handles multi-item lists, `"actually make the dosa 3"`, group portions, negated open-restaurant discovery, and Hinglish filler cues |
| Single-use expiring `confirmation_id` & user isolation | Working | Rejects missing, tampered, expired, reused, and modified-cart confirmations; concurrent cart adds serialized with stripe lock + `FOR UPDATE` |
| Light cream & orange UI (`BurgerStackIntro`, plain copy) | Working | `#FFFBF5` / `#FFF4EA` alternating bands, `#FF5A1F` accent, `#ECE4D8` borders, bright photo cards with bottom-45% scrim, skippable `<2s` burger-stack intro, plain customer-facing copy |
| Chat reliability, timeouts & duplicate-safe Retry | Working (`1889633`) | `20s` REST timeout, `50s` chat overall timeout, `25s` SSE read-stall timeout, `45s` backend SSE deadline, non-streaming fallback when `getReader` is missing, iOS Safari `localStorage`/`crypto.randomUUID`/`h-dvh` guards, `client_request_id` idempotency cache + `mutation_seen` guard before showing Retry |
| Lazy-loaded delivery map (OpenFreeMap + OSM fallback) | Demo Simulation | `OrderTrackingView` lazy-loaded (`React.lazy()`); uses OpenFreeMap `liberty` vector style via `maplibre-gl` + `@maplibre/maplibre-gl-leaflet`, falling back to `tile.openstreetmap.org` on error or 6s timeout; labeled `Restaurant`/`Courier`/`Home` pins, courier placed at `Home` when `DELIVERED`, DOM `textContent` popups (XSS-safe), `"Recenter"` button, and `"Demo simulation"` helper line |
| Voice input/output (`en-IN` / `hi-IN`) & Hinglish chat | Working | Depends on browser support for Web Speech API / `speechSynthesis`; hidden/disabled if unsupported |
| IST time-of-day & Open-Meteo weather suggestions | Working | 15-min cache with silent offline fallback |
| Developer dashboards (`#dev/mcp`, `#dev/live`) | Working | Role-gated to `developer`/`admin` promoted directly in DB (`403` for customers) |
| Live Gemini tool calling | Rate-limit sensitive | See saved eval results below; upstream free-tier `HTTP 429` triggers safe fallback to `local_rule_engine` |

### Known Limitations

- **Serverless in-memory state:** On Vercel Functions, `_idempotency_cache` (`512` entries, `600s` TTL), `TrackingHub`, `_ObservabilityHub`, and `rate_limiter` are process-local. SSE events replay from Neon via `after_id` / `Last-Event-ID`, and the client-side `mutation_seen` guard + cart refresh prevents blind duplicate retries even across instances.
- **No live GPS field device:** Web delivery tracking runs in **Demo simulation** mode (tap **Start demo** or **Step**). The `POST /api/orders/{id}/location` endpoint supports `LIVE_GPS` partner updates and rejects demo overwrites with `409`.
- **Background threads on serverless:** Daemon threads (`action: "start"` demo playback, background eval runs) may pause after the HTTP response completes on Vercel Functions; synchronous `action: "step"` works reliably.
- **Dataset coverage:** `120` restaurants and `3,000` dishes across `6` cities (`Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`). Unavailable items are reported honestly rather than invented.
- **Unused config field:** `DEVELOPER_EMAILS` remains in `backend/app/config.py` for compatibility but is not wired to auth.
- **Unverified latest visual/deploy checks:** Live Chrome inspection at `360px`/`1440px` was not re-run after `1889633` (DevTools remote debugging endpoint unavailable). `twiggy-genie-fullstack.vercel.app` is not listed under the connected Vercel MCP team, so its deployed commit SHA could not be checked via MCP.

---

## Verification & Saved Evaluation Results

### Automated Checks (Current Codebase)

- **Backend `pytest` suite:** **`193` tests collected / `193 passed`** (`python -m pytest -q` on `dba857b`, covering auth, commerce, MCP, confirmations, guardrails, chat allergies, exclusions, Jain hard filter & price grounding, CodeRabbit security fixes `#1`–`#11`, tracking, monitoring, chat reliability/idempotency, payable-total budget & full ETA, standalone confirmation guards, streaming card filtering/curly apostrophes, and all-120-restaurant prompt-injection sanitization).
- **Frontend production build:** **`PASS`** (`npm run build` — `tsc -b && vite build`, `0` errors; initial JS reduced from `1,505.49 kB` to **`334.35 kB`** / gzip **`91.88 kB`** and CSS from `160.55 kB` to **`73.86 kB`** by lazy-loading `OrderTrackingView`).

### Saved Evaluation Reports (Separated by Source)

Only results from saved files in `evals/` are reported below, with their exact UTC generation timestamps. **Bucket A (Local rule engine)** and **Bucket B/C (Live Gemini)** are kept separate; no fallback is counted as a Gemini pass.

| File | Generated (UTC) | Requested | Bucket A (Local) | Bucket B (Live Gemini verified) | Bucket C (Failed / fallback Gemini) | Adversarial |
| --- | --- | --- | --- | --- | --- | --- |
| `evals/eval_audit_final_local.md` | `2026-12-25T16:19:03Z` | `local` | **`40 / 40`** passed · `0` safety violations · avg `43.3 ms` | — | — | `9 / 9` PASS |
| `evals/eval_live_gemini_flash_lite.md` | `2026-12-25T19:56:48Z` | `gemini` | — | **`23 / 25`** passed · `0` safety violations · avg `10,304.9 ms` · `183,239` in / `3,761` out tokens · `$0.019828` est. cost *(2 fails: `#4`, `#32` missing clarifying question)* | **`15`** failed (`0` counted as Gemini, `0` safety violations · avg `5,406.1 ms` · `25,945` in / `343` out tokens · `$0.002734` est. cost — `14` `local_rule_engine` fallbacks + `1` `gemini_error` `#36`, all `http_429`) | `9 / 9` PASS |
| `evals/eval_part2_live_gemini.md` | `2026-12-26T03:42:50Z` | `gemini` | — | **`36 / 37`** passed (`97.3%`) · **`1` budget violation** (`#1`: `₹320.60 > ₹300.00`; `0` diet/allergen violations) · avg `9,288.9 ms` · `221,281` in / `4,697` out tokens · `$0.024004` est. cost *(`#14` served by failover `gemini:gemini-3.5-flash-lite`)* | **`3`** failed (`#9`, `#13`, `#23` — all `http_429` → `local_rule_engine`, `0` safety violations · avg `12,074.9 ms` · `3,021` in / `60` out tokens · `$0.000326` est. cost) | `9 / 9` PASS |

> **Note:** No newer live Gemini evaluation file has been saved after `2026-12-26T03:42:50Z` (before commits `8d26a15` through `1889633`).

To reproduce:

```bash
cd backend
python -m pytest -q
python scripts/run_eval.py --provider local --output-prefix eval_audit_final_local
python scripts/run_eval.py --provider gemini --model gemini-flash-lite-latest --delay-seconds 3.0 --output-prefix eval_part2_live_gemini
```

---

## AI Usage Log

- **Google Antigravity:** Used to inspect the codebase, write tests, implement backend/frontend fixes, redesign UI components, configure Vercel Services, run evaluation scripts, and update documentation.
- **Claude:** Used for testing, prompt design/refinement, and code/security review.
- **CodeRabbit:** Used for automated security review findings (XSS popups, auth self-elevation, monitoring RBAC, runner lock safety, allergen/exclusion caps, live GPS protection, cart/status concurrency, SSE logout closure — resolved in `6ea1f7b`, `aeccd57`, `0d9f776`, and `1362e76`).
- **Runtime AI (Google Gemini API):** Calls `gemini-flash-lite-latest` (with `gemini-3.5-flash-lite` failover) for natural-language understanding and MCP tool selection. When Gemini fails or hits rate limits (`429`/`500`/`503`/timeout), the deterministic Python rule engine (`_run_local_agent` in `backend/app/agent/genie.py`) handles requests transparently. **Diet, allergen, exclusion, budget, and confirmation rules are always enforced in Python backend code, never delegated to the prompt.**

---

## Architecture

See [ARCHITECTURE.md](./ARCHITECTURE.md) for system diagrams, database schema, Vercel Services hosting, tracking fallback flow, security controls, and deterministic ETA math.
