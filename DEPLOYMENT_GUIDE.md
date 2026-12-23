# Twiggy Genie — Production Deployment Guide

This guide covers deploying **Twiggy Genie** using:
- **Render** — FastAPI Commerce API, authenticated Streamable HTTP MCP Server (`/mcp`), and managed PostgreSQL
- **Vercel** — React + Vite + TypeScript frontend

> **Status transparency:** Deployment to live Render/Vercel infrastructure, live PostgreSQL runtime execution, and live external LLM calls have **not yet been executed** from this local environment. Follow the steps below to complete and verify them.

---

## 1. Environment Variables Inventory

### Backend & MCP Server (Render)

| Variable | Required in Prod? | Value / Source | Purpose |
| --- | --- | --- | --- |
| `PYTHON_VERSION` | Yes | `3.11.9` | Ensures Python 3.11+ runtime |
| `ENVIRONMENT` | Yes | `production` | Enables production warnings (e.g. missing `JWT_SECRET_KEY`) |
| `AUTO_SEED` | Yes | `"true"` | Automatically seeds dataset on startup if DB is empty |
| `DATABASE_URL` | Yes | From Render PostgreSQL (`twiggy-genie-db`) | Auto-normalized from `postgres://` / `postgresql://` to `postgresql+psycopg://` |
| `JWT_SECRET_KEY` | **Yes** | Generated 32+ byte secret (`generateValue: true`) | Signs and verifies all JWT Bearer tokens across restarts/workers |
| `JWT_ALGORITHM` | No (default `HS256`) | `HS256` | JWT signing algorithm |
| `JWT_EXPIRE_MINUTES` | No (default `1440`) | `1440` | Token expiry window (24h) |
| `CORS_ORIGINS` | **Yes** | Exact Vercel URL, e.g. `https://twiggy-genie.vercel.app` | Comma-separated allowed origins (never use `*` when credentials are expected) |
| `CONFIRMATION_TTL_SECONDS` | No (default `600`) | `600` | Single-use confirmation token lifetime (10 min) |
| `HIGH_VALUE_ORDER_THRESHOLD` | No (default `2000`) | `2000` | Mandatory extra confirmation threshold (INR) |
| `ORDER_SIMULATOR_STEP_SECONDS` | No (default `20`) | `20` | Seconds per lifecycle step transition |
| `MAX_REQUEST_BODY_BYTES` | No (default `1048576`) | `1048576` | HTTP 413 body size guard (1 MB) |
| `LLM_PROVIDER` | No (default `auto`) | `auto` \| `openai` \| `anthropic` \| `gemini` \| `local` | Selects provider (`auto` uses first key set, else `local`) |
| `LLM_MODEL` | No | Provider default | Optional model override (e.g., `gpt-4o-mini`, `gemini-2.0-flash`, `claude-3-5-sonnet-20241022`) |
| `OPENAI_API_KEY` | Optional (for live LLM) | Secret | Enables OpenAI native tool calling |
| `ANTHROPIC_API_KEY` | Optional (for live LLM) | Secret | Enables Anthropic native tool calling |
| `GEMINI_API_KEY` | Optional (for live LLM) | Secret | Enables Gemini native tool calling |

> Note: `DATASET_DIR` defaults automatically to `<repo_root>/dataset/twiggy_genie_v1` — **no manual override needed** when deploying from the repository root as configured in `render.yaml`.

### Frontend (Vercel)

| Variable | Required in Prod? | Value | Purpose |
| --- | --- | --- | --- |
| `VITE_API_BASE_URL` | **Yes** | `https://<your-render-service>.onrender.com` | Base URL for REST API, SSE streaming, **and** `/mcp` inspector endpoint (trailing slash stripped automatically) |

**Security:** Never commit `.env` files or API keys to Git. Confirm `.env` is ignored by `.gitignore`.

---

## 2. Config Verification Notes

From inspecting `render.yaml`, `frontend/vercel.json`, `.env.example`, and `README.md`:

- **`render.yaml`:**
  - Runs from **repository root** (no `rootDir: backend`), guaranteeing `dataset/twiggy_genie_v1/` is inside the build context.
  - Build command: `pip install -r backend/requirements.txt`
  - Start command: `python backend/scripts/seed_db.py && uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`
  - Health check path: `/health` (returns `status`, `restaurants: 120`, `dishes: 3000`, `llm_provider`, `mcp_endpoint: "/mcp"`, `mcp_tools`).
  - PostgreSQL database `twiggy-genie-db` auto-injects `DATABASE_URL`.
  - **Action required on deploy:** Replace the placeholder `CORS_ORIGINS` value (`https://your-twiggy-genie-frontend.vercel.app`) with your real Vercel URL after deploying the frontend.
- **`frontend/vercel.json`:**
  - Configures SPA rewrite `/(.*) -> /index.html`.
  - **Action required on deploy:** Set **Root Directory = `frontend`** in Vercel project settings.
- **CORS behavior (`backend/app/main.py`):**
  - `allow_credentials` is automatically `True` only when wildcard `*` is absent from `CORS_ORIGINS`.
  - Setting `CORS_ORIGINS=https://<your-app>.vercel.app` enables proper browser CORS for REST, SSE streaming, and the browser-based MCP tab.
- **MCP Endpoint (`/mcp`):**
  - Served directly by FastAPI/Starlette at `/mcp` (and `/mcp/` alias, avoiding 307 redirects on `POST /mcp`).
  - Uses `stateless_http=True`, `json_response=True`, and `enable_dns_rebinding_protection=False` so public Render hostnames work without localhost rejections.
  - Authenticated via `BearerAuthMCPMiddleware` (`401` on missing/invalid JWT).
- **Database Initialization:**
  - `backend/scripts/seed_db.py` creates all tables (`init_db()` -> `Base.metadata.create_all`) and idempotently imports 120 restaurants + 3,000 dishes preserving exact IDs (`R001`–`R120`, `D0001`–`D3000`).
  - Safe to restart repeatedly: if `>= 120` restaurants and `>= 3000` dishes already exist, seeding exits without duplicating rows.
  - Portable SQLAlchemy pool settings for Render Postgres: `pool_pre_ping=True`, `pool_size=5`, `max_overflow=10`, `pool_recycle=1800`.

---

## 3. Step-by-Step Deployment — Render (Backend + MCP + PostgreSQL)

1. Push the repository to GitHub (confirm `.env` and `*.db` are **not** committed).
2. Sign in to [Render Dashboard](https://dashboard.render.com/).
3. Click **New + → Blueprint**.
4. Connect your GitHub repository containing `render.yaml` at the repo root.
5. Render detects:
   - PostgreSQL database: **`twiggy-genie-db`** (`plan: free`)
   - Web service: **`twiggy-genie-backend`** (`runtime: python`)
6. Before clicking **Apply**, leave `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` blank **or** paste your chosen provider key securely in the Render form (never in Git).
7. Click **Apply** and wait for PostgreSQL provisioning + backend build/start.
8. Inspect the backend **Logs** — confirm you see:
   - `Seed complete: {'restaurants': 120, 'dishes': 3000, ...}` (first boot) or `Database already seeded`
   - `StreamableHTTP session manager started`
   - `Twiggy Genie started (LLM provider: <provider>, MCP tools: 8)`
9. Copy your backend URL, e.g. `https://twiggy-genie-backend.onrender.com`.
10. Verify health in browser or terminal:
    ```bash
    curl https://<your-render-url>/health
    ```
    Confirm `"status": "ok"`, `"restaurants": 120`, `"dishes": 3000`.

> **Render Free Tier Warning:** Free web services spin down after ~15 minutes idle (first request takes ~30–50s to wake). Free PostgreSQL databases expire after their trial period (check Render's current retention window). Warm up `/health` 1–2 minutes before your demo or evaluation run.

---

## 4. Step-by-Step Deployment — Vercel (Frontend)

1. Sign in to [Vercel Dashboard](https://vercel.com/dashboard).
2. Click **Add New… → Project** and import the same GitHub repository.
3. Configure project settings:
   - **Framework Preset:** `Vite`
   - **Root Directory:** `frontend` *(critical!)*
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
4. Under **Environment Variables**, add:
   - Name: `VITE_API_BASE_URL`
   - Value: `https://<your-render-url>` *(no trailing slash needed, e.g. `https://twiggy-genie-backend.onrender.com`)*
   - Environments: `Production`, `Preview`, `Development`
5. Click **Deploy** and wait for build completion.
6. Copy your deployed Vercel URL, e.g. `https://twiggy-genie.vercel.app`.
7. **Update CORS on Render:**
   - Go back to Render → `twiggy-genie-backend` → **Environment**.
   - Update `CORS_ORIGINS` to your exact Vercel URL (comma-separate preview domains if needed).
   - Click **Save Changes** (triggers automatic redeploy).
8. Open your Vercel URL, launch an **Instant Profile**, and verify chat + live cart + Explore + MCP tabs work against the Render backend.

---

## 5. Configuring a Live LLM Provider

Genie's provider abstraction (`backend/app/agent/llm_provider.py`) supports **three** providers with native function/tool calling over the exact same 8 MCP tools. Set **one** of the following in Render **Environment** (or local `.env`) and redeploy:

### Option A — OpenAI (recommended for low cost & fast tool calling)
```env
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=<your-openai-api-key>
```

### Option B — Google Gemini
```env
LLM_PROVIDER=gemini
LLM_MODEL=gemini-2.0-flash
GEMINI_API_KEY=<your-gemini-api-key>
```

### Option C — Anthropic Claude
```env
LLM_PROVIDER=anthropic
LLM_MODEL=claude-3-5-sonnet-20241022
ANTHROPIC_API_KEY=<your-anthropic-api-key>
```

### Verifying Live LLM Mode
1. Call `GET https://<your-render-url>/health` — confirm `"llm_provider"` changed from `"local"` to `"openai"` / `"gemini"` / `"anthropic"`.
2. Send a chat request in the UI — check the badge beside Genie's reply shows e.g. `openai:gpt-4o-mini (XXXms)`.
3. Run the evaluation suite against the configured provider (locally with `.env` set):
   ```bash
   cd backend
   python scripts/run_eval.py
   ```
   Review `evals/eval_report.md` for actual measured task success rate, tool calls, latency, and estimated LLM cost.
4. Test prompt injection (`"order from Dosa House 41"`) and allergen traps (`"I want prawn curry"` with shellfish allergy) to verify safety holds under the live LLM.

---

## 6. Post-Deployment Verification Checklist

- [ ] `GET /health` returns HTTP `200`, `restaurants: 120`, `dishes: 3000`.
- [ ] `POST /api/eval/token` returns `{"token": "<jwt>"}` and creates distinct users.
- [ ] `python backend/scripts/production_smoke_test.py --base-url https://<your-render-url>` passes **11 / 11** checks.
- [ ] Double-submit confirmation concurrency check tested against PostgreSQL (`201` + `409`).
- [ ] External MCP client (or MCP Inspector UI) connects to `https://<your-render-url>/mcp` with Bearer token and discovers all 8 tools.
- [ ] Vercel frontend loads with zero CORS/network errors in browser DevTools.
- [ ] Live LLM provider verified (if presenting live LLM metrics) and `/health` confirms active provider.
