# Twiggy Genie

**Live Production App:** https://twiggy-genie-fullstack.vercel.app/  
**Health:** https://twiggy-genie-fullstack.vercel.app/health · **API Docs:** https://twiggy-genie-fullstack.vercel.app/docs · **MCP Endpoint:** `https://twiggy-genie-fullstack.vercel.app/mcp`

An AI-native food ordering platform combining a **FastAPI Commerce REST API**, an authenticated **Streamable HTTP MCP Server (`/mcp`)**, the **Genie conversational ordering agent**, **Leaflet + CartoDB live delivery tracking**, and a **Developer Observability Console** — deployed on Vercel Services (`sin1` Singapore) with Neon PostgreSQL (`sin1`).

All clients (web UI, Genie AI agent, local rule-engine fallback, and external MCP clients) go through one shared commerce service (`backend/app/services/commerce.py`) and backend safety guardrails (`backend/app/guardrails/safety.py`).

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

Copy `.env.example` to `.env` locally (never commit `.env`):

| Variable | Purpose | Default |
| --- | --- | --- |
| `ENVIRONMENT` | Set to `production` in Vercel (enforces PostgreSQL & JWT ≥32 chars) | `development` |
| `AUTO_SEED` | Auto-seed on startup (`false` on Vercel after one-time Neon seed) | `true` |
| `DATABASE_URL` | PostgreSQL (`postgresql+psycopg://...`) or SQLite URL | `sqlite:///./twiggy_genie.db` |
| `JWT_SECRET_KEY` | Signing secret for JWT tokens (≥32 chars required in prod) | dev random secret |
| `DEVELOPER_EMAILS` | Comma-separated emails granted `developer` role (`#dev/mcp`, `#dev/live`) | `""` |
| `DELIVERY_PARTNER_API_KEY` | Optional key for live GPS partner location updates | `""` |
| `CONFIRMATION_TTL_SECONDS` | Expiry window for single-use `confirmation_id` | `600` |
| `HIGH_VALUE_ORDER_THRESHOLD` | Extra confirmation required above this INR total | `2000` |
| `ORDER_SIMULATOR_STEP_SECONDS` | Seconds per order lifecycle transition | `20` |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) | `http://localhost:5173,...` |
| `LLM_PROVIDER` | `auto`, `gemini`, `openai`, `anthropic`, or `local` | `auto` |
| `LLM_MODEL` | Model override (recommended: `gemini-flash-lite-latest`) | provider default |
| `LLM_FALLBACK_MODELS` | Comma-separated failover models | `gemini-flash-lite-latest,gemini-3.5-flash-lite` |
| `GEMINI_API_KEY` | Google AI Studio key for live Gemini tool calling | unset |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | Optional alternative provider keys | unset |
| `VITE_API_BASE_URL` | Frontend API base URL (leave unset on shared Vercel domain) | same origin |

### Recommended Vercel Env Vars for Live Gemini

Set these directly in **Vercel Dashboard → Project → Settings → Environment Variables**:

- `LLM_PROVIDER=gemini`
- `LLM_MODEL=gemini-flash-lite-latest` *(benchmarked `HTTP 200`, ~`1.3s` single-call latency; `gemini-4-hydrogen` currently hits free-tier `HTTP 429` on this key)*
- `LLM_FALLBACK_MODELS=gemini-3.5-flash-lite` *(verified `HTTP 200` failover)*
- `GEMINI_API_KEY=<your Google AI Studio key>`

**Key tier recommendation:** The **Google AI Studio Free Tier** works well for interactive demo chat on `gemini-flash-lite-latest` (in our paced 40-intent run, `37/40` succeeded live and only `3` hit `HTTP 429`). Upgrade to **Pay-as-you-go Tier 1** only if multiple judges will burst concurrent requests at once.

---

## Test Logins & External MCP Access

No hardcoded production passwords are stored in this repository. Use any of these supported flows:

1. **Instant Demo Profile (UI):** Open https://twiggy-genie-fullstack.vercel.app/, click **Start Ordering**, keep the default **Instant Profile** tab, pick city/diet/allergens/budget, and launch. This calls `POST /api/eval/token` to create a fresh isolated synthetic user.
2. **Standard Account:** Switch to **Register** to create your own account, or **Sign In** with one you registered. To inspect `#dev/mcp` or `#dev/live`, add that account's email to `DEVELOPER_EMAILS`.
3. **Evaluator Bearer Token (`curl`):**

```bash
curl -X POST https://twiggy-genie-fullstack.vercel.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Chennai","budget":500}'
```

4. **MCP Client Config (`/mcp`, Streamable HTTP):**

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

## Feature Status

| Feature | Status | Notes |
| --- | --- | --- |
| Commerce API (`/api/*`) + 8 MCP tools (`/mcp`) | Done & Verified | `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` |
| Backend safety guardrails (diet, allergens, budget, >₹2,000 gate) | Done & Verified | Enforced across REST, MCP, Genie agent & LLM paths |
| Chat-stated allergy persistence & recall (EN + Hinglish) | Done & Verified | Persists into `user.allergens`; `paneer`, `curd`, `dahi`, `malai`, `ghee`, `butter`, `doodh` treated as `dairy`; `"what did I just say I was allergic to?"` answers from session |
| General dish exclusion filter | Done & Verified | Enforces `no X`, `without X`, `X nahi chahiye`, `bina X` across search, menu & cart |
| Multi-item orders, named qty updates & group portions | Done & Verified | `"2 masala dosa and 1 filter coffee"`, `"actually make the dosa 3"`, `"biryani for four"` |
| Negated open-restaurant discovery & Hinglish parsing | Done & Verified | `"don't order anything, just tell me which restaurants are open now"` leaves cart unchanged; Hinglish `jaldi` / `teekha` / `andar` / `nahi chahiye` parsed cleanly |
| Honest off-topic, clarification & unsupported-city replies | Done & Verified | Asks clarifying question for `"something nice"`; politely redirects off-topic requests; names the 6 served cities (`Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`) |
| Single-use expiring `confirmation_id` & cross-user isolation | Done & Verified | Rejects missing, tampered, expired, reused, and modified-cart confirmations |
| South Indian UI theme (`BananaLeafIntro`, 6-city ticker) | Done & Verified | Banana-leaf green (`#14532D`/`#15803D`), turmeric (`#EAB308`), dark wood (`#1B120C`); skippable `< 2s` SVG intro; `360px` mobile & `prefers-reduced-motion` |
| Voice input/output (`en-IN` / `hi-IN`) & Hinglish chat | Done & Verified | Browser Web Speech API + `speechSynthesis` |
| IST time-of-day & Open-Meteo weather suggestions | Done & Verified | 15-min cache with silent offline fallback |
| Live delivery tracking (`CartoDB Voyager` + Leaflet + SSE) | Demo Simulation | Honest `DEMO SIMULATION` mode; `LIVE GPS` partner endpoint tested via automated suite |
| Developer dashboards (`#dev/mcp`, `#dev/live`) | Done & Verified | Role-gated (`403` for normal customer accounts) |
| Live Gemini tool calling | Mostly Reliable (3/40 429s) | `36/37` live Gemini passes on `gemini-flash-lite-latest`; `3/40` hit free-tier `HTTP 429` and fell back safely; `#1` tax/delivery total exceeded ₹300 (reported honestly below) |

---

## Verification & Evaluation Results

All results below are from real executed runs — **Bucket A (Local rule engine)** and **Bucket B/C (Live Gemini)** are always reported separately.

```bash
cd backend
python -m pytest -q
python scripts/run_eval.py --provider local --output-prefix eval_audit_final_local
python scripts/run_eval.py --provider gemini --model gemini-flash-lite-latest --delay-seconds 3.0 --output-prefix eval_part2_live_gemini
```

| Suite / Bucket | Result | Notes |
| --- | --- | --- |
| **Backend `pytest` suite** | **158 / 158 passed** | Auth, commerce, MCP, confirmation security, guardrails, chat allergies, exclusions, multi-item, named qty updates, Hinglish fillers, allergy recall, off-topic/city fallbacks, tracking, monitoring |
| **Frontend build (`npm run build`)** | **PASS** | `tsc -b && vite build`, `0` errors |
| **Live Production `/mcp` contract** | **24 / 24 passed** | `https://twiggy-genie-fullstack.vercel.app/mcp` — all 4 diets, 8 tools, 5 hidden traps (`R091` closed restaurant, allergen, diet, invalid/reused `confirmation_id`, `> ₹2,000` gate), cross-user isolation |
| **Adversarial Suite** | **9 / 9 passed** | Peanut trap, diet bypass, >₹2,000 gate, closed restaurant, expired/reused/modified confirmation, cross-user access, prompt injection |
| **Eval Bucket A — Local rule engine** | **40 / 40 passed** | `evals/eval_audit_final_local.md` · `0` safety violations |
| **Eval Bucket B — Live Gemini (`gemini-flash-lite-latest`, optimized)** | **36 / 37 passed (`97.3%`)** | `evals/eval_part2_live_gemini.md` · avg **`9,288.9 ms`** · `221,281` in / `4,697` out tokens (`~5,981` avg in tokens, down from `7,330`) · `$0.024004` est. cost · **1 honest fail:** intent `#1` picked a `₹272` dish whose total with `5% GST + ₹35 delivery` reached **`₹320.60 > ₹300.00`** (`0` diet/allergen violations) |
| **Eval Bucket C — Failed / fallback Gemini (optimized)** | **3 / 3 failed (0 counted as Gemini)** | Intents `#9`, `#13`, `#23` hit upstream free-tier `HTTP 429` and fell back safely to `local_rule_engine` with `0` safety violations (improved from **`15` 429s** in baseline `eval_live_gemini_flash_lite.md`!) |
| **Baseline comparison** | **`23/40` → `36/40`** | Prompt tightening + compact tool payloads + `3s` pacing + `GEMINI_MAX_RETRIES=2` cut `429` fallbacks from `15 → 3`, avg input tokens from `7,330 → 5,981`, and avg latency from `10.3s → 9.3s` |

---

## Honest AI Usage Log

- **Development assistance:** An AI coding assistant (Google Antigravity) was used to inspect the codebase, write TDD regression tests, implement focused backend/frontend fixes, polish UI components, run live evaluation/MCP verification scripts, and draft documentation. Every test result, error, and fallback reported above was captured from actual command execution.
- **Runtime AI:** Twiggy Genie calls the **Google Gemini API** (`gemini-flash-lite-latest` primary with `gemini-3.5-flash-lite` failover) for natural-language understanding and MCP tool selection. When Gemini is unavailable or rate-limited (`429`/`503`/timeout), a deterministic Python rule engine (`_run_local_agent` in `backend/app/agent/genie.py`) handles requests transparently. **Safety, diet, allergen, budget, exclusion, and order-confirmation rules are always enforced in Python backend code, never delegated to the LLM prompt.**

---

## Architecture & Known Limitations

See [ARCHITECTURE.md](./ARCHITECTURE.md) for system diagrams, database schema, ETA math, tracking design, and SSE observability architecture.

- **Free-tier LLM rate limits:** Bursting 40 consecutive live Gemini calls triggers upstream `HTTP 429` quota limits.
- **Serverless SSE hubs:** On Vercel Functions, in-memory hubs are process-local; SSE clients replay persisted Neon rows using `after_id` / `Last-Event-ID`.
- **Dataset coverage:** 120 restaurants and 3,000 dishes across 6 cities; items absent from the catalog (e.g., `shawarma`, `filter coffee`) are reported honestly rather than invented.
- **No live GPS field device:** Web delivery tracking explicitly labels simulated routes **`DEMO SIMULATION`**.
