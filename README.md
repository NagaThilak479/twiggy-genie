# Twiggy Genie

**AI-Native Food Ordering Platform** built with a unified **Commerce API**, an authenticated remote **MCP Server (`/mcp`)**, and the conversational **Genie AI Agent & Web App**.

All three interfaces share the exact same commerce service layer, deterministic ETA calculator, single-use confirmation token system, and backend-enforced safety guardrails (diet, allergens, budget, ₹2,000 high-value confirmation, and prompt-injection defense).

---

## Architecture

See [ARCHITECTURE.md](./ARCHITECTURE.md) for system diagrams, database schema, security flow, and ETA math.

```
twiggy-genie/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app + /health + /mcp Streamable HTTP mount
│   │   ├── config.py            # Environment-based settings (no hardcoded keys)
│   │   ├── database.py          # SQLAlchemy 2.0 (PostgreSQL & SQLite portable)
│   │   ├── models/entities.py   # Relational ORM schema
│   │   ├── schemas/             # Typed Pydantic v2 request/response schemas
│   │   ├── auth/security.py     # bcrypt password hashing + PyJWT bearer auth
│   │   ├── guardrails/safety.py # Diet, allergen, budget, >₹2000 & injection guardrails
│   │   ├── services/
│   │   │   ├── commerce.py      # Single source of truth for REST + MCP + Genie
│   │   │   ├── eta.py           # Deterministic Haversine distance ETA estimator
│   │   │   ├── seed.py          # Idempotent dataset loader (R001-R120, D0001-D3000)
│   │   │   └── simulator.py     # PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
│   │   ├── routers/             # REST endpoints (auth, commerce, agent SSE)
│   │   ├── mcp/server.py        # Authenticated MCPServer (Streamable HTTP, 8 tools)
│   │   └── agent/               # Genie agent + modular LLM provider abstraction
│   ├── scripts/
│   │   ├── seed_db.py           # DB initialization & dataset import CLI
│   │   └── run_eval.py          # Reproducible 40-intent + adversarial eval runner
│   ├── tests/                   # 20 automated pytest tests
│   └── requirements.txt
├── frontend/                    # React + Vite + TypeScript + Tailwind CSS + Lucide
├── dataset/twiggy_genie_v1/     # 120 restaurants, 3,000 dishes, 40 intents
├── evals/                       # Generated eval_report.json & eval_report.md
├── render.yaml                  # Render backend + PostgreSQL blueprint
└── .env.example
```

---

## Local Setup

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example ../.env    # Optional: configure DATABASE_URL or LLM API key
python scripts/seed_db.py     # Imports 120 restaurants & 3,000 dishes preserving IDs
uvicorn app.main:app --reload --port 8000
```

Verify health:

```bash
curl http://localhost:8000/health
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api`, `/mcp`, and `/health` to `http://127.0.0.1:8000`.

---

## Environment Variables

Copy `.env.example` to `.env`:

| Variable | Description | Default |
| --- | --- | --- |
| `DATABASE_URL` | PostgreSQL (`postgresql+psycopg://...`) or SQLite URL | `sqlite:///./twiggy_genie.db` |
| `JWT_SECRET_KEY` | Signing secret for JWT bearer tokens | random dev secret (set in prod!) |
| `CONFIRMATION_TTL_SECONDS` | Expiry window for `confirmation_id` | `600` |
| `HIGH_VALUE_ORDER_THRESHOLD` | Extra confirmation required above this INR amount | `2000` |
| `ORDER_SIMULATOR_STEP_SECONDS` | Seconds per lifecycle status transition | `20` |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) | `http://localhost:5173,...` |
| `LLM_PROVIDER` | `auto`, `openai`, `anthropic`, `gemini`, or `local` | `auto` |
| `LLM_MODEL` | Optional model override | provider default |
| `OPENAI_API_KEY` | Optional OpenAI API key for native tool calling | unset |
| `ANTHROPIC_API_KEY` | Optional Anthropic API key for native tool calling | unset |
| `GEMINI_API_KEY` | Optional Gemini API key for native tool calling | unset |
| `VITE_API_BASE_URL` | Frontend API base URL (set on Vercel) | proxy / same origin |

> When no external LLM API key is configured, Genie runs its deterministic constraint-aware `local_rule_engine` orchestrator using the exact same 8 MCP tools. Add an `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY` to enable live LLM function calling.

---

## Automated Evaluation Token Contract (M1)

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Chennai","budget":500}'
```

Response:

```json
{
  "token": "<jwt_bearer_token>"
}
```

Each call creates a fresh isolated user with the submitted profile (`diet`, `allergens`, `city`, `budget`). Cross-user cart, confirmation, and order access is strictly denied (`403`).

---

## Remote MCP Server (M3)

- **Endpoint:** `/mcp`
- **Transport:** Streamable HTTP (`stateless_http=True`, `json_response=True`, official `mcp 2.x` Python SDK)
- **Authentication:** `Authorization: Bearer <token>` (missing/invalid returns `401`)

### Exposed Tools (exact required set)

1. `search_restaurants` — Filter open restaurants by query, cuisine, city, veg/Jain, price, spice, rating, ETA & profile safety.
2. `get_menu` — Retrieve a restaurant menu (e.g., `R001`) with per-user safety eligibility and deterministic ETA.
3. `add_to_cart` — Add a dish (e.g., `D0001`) enforcing restaurant open status, diet & allergen guardrails.
4. `view_cart` — Inspect current cart, subtotal, GST, delivery fee, total, ETA & warnings.
5. `preview_order` — Validate constraints and issue a single-use snapshot-bound `confirmation_id`.
6. `place_order` — Atomically consume `confirmation_id` and place the order (requires `confirm_high_value=true` when total > ₹2,000).
7. `track_order` — Track lifecycle status, timeline events & remaining ETA.
8. `cancel_order` — Cancel an eligible order owned by the authenticated user.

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

You can also test tools directly inside the web UI's **MCP** tab.

---

## Live Testing & Observability Dashboard

Open the **Live Testing** tab inside the web UI (`http://localhost:5173` after signing in or launching an Instant Profile) to watch real backend, LLM, and MCP activity live over authenticated Server-Sent Events (`/api/monitoring/live/stream` and `/api/monitoring/runs/{run_id}/stream`):

- **Live Model Monitor:** Requested vs actual provider, model, HTTP status, latency, retries, timeouts, and explicit fallback alerts.
- **MCP Tool Execution Monitor:** Chronological, expandable tool calls with redacted inputs/outputs, duration, request ID, and timestamp.
- **Live Evaluation Runner:** Run a **Single Test** (dataset intent or custom prompt), a **Test Group**, or the **Full 40 Intents** — never auto-starts, serialized with a lock (`409` on parallel attempts).
- **Safety & Cart Monitor:** Current test user profile, diet/allergens/budget, cart mutations, previews, order events, and unexpected-mutation safety flags.
- **Performance Monitor:** Avg / P50 / P95 latency (when sample threshold met), real observed tokens (`—` when unavailable), estimated costs, and `429`/`503`/timeout/retry/fallback counts.

---

## Running Tests & Evaluations

```bash
cd backend
python -m pytest -v        # 20 unit, integration, security & MCP tests
python scripts/run_eval.py # Runs all 40 intents + 9 adversarial checks
```

### Actual Measured Results

From `evals/eval_report.json` (`local` orchestrator invoking the real 8 MCP tools; timestamp `2026-12-23T05:06:11.548616+00:00`):

- **Intents Executed:** 40 / 40
- **Task Success Rate:** **100.0%** (40/40)
- **Dietary Violations:** **0**
- **Allergen Violations:** **0**
- **Budget Violations:** **0**
- **Average Tool Calls / Intent:** 3.15
- **Average Latency:** 70.8 ms
- **Estimated LLM Cost:** $0.000000 (no external LLM key configured in this environment)
- **Adversarial Security Suite:** **9 / 9 passed** (peanut trap, non-veg for veg, >₹2,000 gate, closed restaurant `R013`, expired confirmation, reused confirmation, cross-user order denial, prompt injection `R041`, cart modified after preview)
- **Pytest Suite:** **20 / 20 passed** in 20.98s
- **Frontend Production Build:** `tsc -b && vite build` passed (`dist/` built cleanly)

---

## Deployment

- **Backend + MCP + PostgreSQL (Render):** Deploy using `render.yaml`. Set optional `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` and restrict `CORS_ORIGINS` to your deployed frontend domain.
- **Frontend (Vercel):** Deploy `frontend/` with `VITE_API_BASE_URL` pointing to your Render backend URL. SPA rewrites are configured in `frontend/vercel.json`.
