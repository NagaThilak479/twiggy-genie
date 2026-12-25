# Twiggy Genie — Cloud Configuration Specification

**Target Stack (Zero-Card / No Paid Billing):**
- **Database:** Existing **Neon PostgreSQL** (Singapore) — already provisioned by user.
- **Backend + MCP:** Google Cloud **Starter Tier** (Cloud Run via Antigravity Apps) — *eligibility pending interactive verification.* Fallback: **Railway** (free/trial, Singapore `asia-southeast1`).
- **Frontend:** **Vercel Hobby** (Root Directory: `frontend`) or a second Starter Tier Cloud Run app.

---

## 1. Backend Container Entrypoint (`Dockerfile`)

Verified in [Dockerfile](file:///D:/Accio/twiggy-genie/Dockerfile):
- Base image: `python:3.11-slim`
- Non-root user: `user` (`uid 1000`)
- Dataset baked in: `DATASET_DIR=/app/dataset/twiggy_genie_v1` (`restaurants.json`, `dishes.json`, `intents.json`)
- Healthcheck: `http://127.0.0.1:${PORT:-7860}/health`
- Start command:
  ```sh
  python backend/scripts/seed_db.py && exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-7860} --workers 1
  ```
- `.dockerignore` excludes `.env`, `.env.*`, `*.db*`, `frontend/node_modules`, `frontend/dist`, `backend/tests`, `__pycache__`, `evals`, `hf-space`.

---

## 2. Backend Environment Variables (Set Only in Hosting UI — Never Commit)

| Variable | Required in Prod | Value / Guidance |
| :--- | :---: | :--- |
| `ENVIRONMENT` | Yes | `production` (enforces PostgreSQL & JWT >= 32 chars) |
| `AUTO_SEED` | Yes | `true` (idempotent; serialized via `pg_advisory_xact_lock(728194021)`) |
| `DATABASE_URL` | **Yes** | Your **Neon pooled** connection string with `?sslmode=require` (auto-normalized to `postgresql+psycopg://` with `prepare_threshold=None`) |
| `JWT_SECRET_KEY` | **Yes** | Cryptographically random string, **>= 32 chars** (generate locally; never print/commit) |
| `LLM_PROVIDER` | Yes | `gemini` |
| `LLM_MODEL` | Yes | `gemini-4-hydrogen` (verified available across plans; monitor intermittent upstream 503/timeout) |
| `GEMINI_API_KEY` | Yes (for live AI) | Your Google AI Studio key (server-side only; never expose to frontend) |
| `CORS_ORIGINS` | **Yes** | Exact deployed frontend HTTPS origin, **no trailing slash** (comma-separated if multiple) |
| `DEVELOPER_EMAILS` | Optional | Comma-separated emails allowed to access `#dev/mcp` and `#dev/live` |
| `DELIVERY_PARTNER_API_KEY` | Optional | Shared secret for authenticated external delivery-partner GPS (`X-Delivery-Api-Key`) |

> **Starter Tier Secret Warning:** Google Cloud Starter Tier does **not** include Secret Manager. Verify whether the Antigravity Apps deployment UI lets you configure custom plaintext Cloud Run env vars. If it does **not**, stop rather than hardcoding secrets and switch backend hosting to **Railway**.

> **Note on `.env.example`:** `ENVIRONMENT`, `AUTO_SEED`, `DEVELOPER_EMAILS`, and `DELIVERY_PARTNER_API_KEY` are read by `backend/app/config.py` and listed in `render.yaml`, though not yet listed in `.env.example`.

---

## 3. Frontend Configuration (Vercel Hobby)

- **Root Directory:** `frontend`
- **Framework Preset:** Vite
- **Build Command:** `npm run build` (`tsc -b && vite build`)
- **Output Directory:** `dist`
- **SPA Rewrite Config:** Already present in [frontend/vercel.json](file:///D:/Accio/twiggy-genie/frontend/vercel.json) (`/(.*) -> /index.html`).
- **Environment Variable:**
  | Variable | Value |
  | :--- | :--- |
  | `VITE_API_BASE_URL` | Exact deployed backend HTTPS URL (no trailing slash) |

---

## 4. Runtime Compatibility & Free-Tier Limits

| Feature | Behavior on Starter Tier (Cloud Run) |
| :--- | :--- |
| **Scaling** | Max `1` instance per service, scales to `0` when idle (expect cold-start delay after inactivity). |
| **In-memory state** | `rate_limiter`, `RevokedToken` cache, `TrackingHub`, and `ObservabilityHub` stay coherent while awake (1 worker / 1 instance) and reset on scale-to-zero; persistent data (`users`, `orders`, `revoked_tokens`, `delivery_locations`, `monitoring_events`) lives in Neon PostgreSQL. |
| **MCP (`/mcp`)** | Stateless Streamable HTTP (`stateless_http=True`, `json_response=True`) — well-suited to Cloud Run. |
| **SSE Streams** | Headers set (`text/event-stream`, `X-Accel-Buffering: no`, `tracking.py` `: keep-alive` every 15s). Expect reconnects across scale-to-zero / request timeout limits; clients support `Last-Event-ID` / `after_id`. |
| **Region** | Starter Tier locks resources to **1 supported region**. Measure latency to Neon Singapore after provisioning. |
| **Custom domains** | Not included on Starter Tier (managed HTTPS subdomain only). |
| **SQLite safety** | Production startup explicitly refuses `sqlite://` URLs. |

---

## 5. Git Hygiene Before Deploying From GitHub

Before any GitHub-linked deployment, note that `main` (`540a9e6`) currently has **29 modified files and untracked Phase 1–3, tracking, landing-page, and audit files**. Review `git status` and explicitly approve committing & pushing (ensuring `.env` and `*.db*` remain excluded — verified `0` tracked today).

