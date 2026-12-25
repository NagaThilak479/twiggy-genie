# Twiggy Genie — Autonomous Cloud Deployment Report

**Generated:** 2026-12-25T17:52+05:30  
**Repository:** `https://github.com/NagaThilak479/twiggy-genie.git` (`D:\Accio\twiggy-genie\`)  
**Git Branch / HEAD:** `main` at `540a9e6` (`feat: finalize Twiggy Genie safety and live monitoring`) — **29 modified files + untracked Phase 1–3, tracking, landing-page, and post-audit sprint files NOT yet committed or pushed** (per rule: no push without explicit approval).  
**Overall Deployment Status:** **BLOCKED at Phase 1 (Account Authentication & CLI Access)** — **0 paid projects created, 0 billing accounts linked, 0 deployments executed, 0 secrets exposed.**

---

## Executive Summary

| Phase | Status | Summary |
| :--- | :--- | :--- |
| **Phase 1 — Account Eligibility** | **BLOCKED** | No Google Cloud / Antigravity Apps account or plugin is connected (`list_plugin_accounts` empty); `gcloud`, `vercel`, `railway`, `agy`, and `docker` CLIs are not installed locally. Live eligibility of your Jio-sponsored 18-month Google AI Pro account **could not be verified** from this session. |
| **Phase 2 — Repository Audit** | **PASS** | `Dockerfile`, `config.py`, `database.py`, `seed.py`, `.dockerignore`, `frontend/vercel.json`, `api.ts`, MCP stateless HTTP, SSE headers, and Git secret hygiene all verified ready for cloud deployment. |
| **Phase 3 — Backend Deploy (Cloud Run Starter Tier)** | **BLOCKED** | Awaits Phase 1 account connection, confirmation of custom env-var support on Starter Tier (no Secret Manager on Starter Tier), and user-side entry of Neon pooled `DATABASE_URL` into the host UI. |
| **Phase 4 — Frontend Deploy (Vercel Hobby / Antigravity Apps)** | **BLOCKED** | Awaits deployed backend HTTPS URL and Vercel (or Antigravity Apps) authentication. |
| **Phase 5 — Public E2E Testing** | **NOT TESTED** | No public URLs exist yet. Local backend `/health` confirmed live (`120` restaurants, `3000` dishes, `8` MCP tools). |
| **Phase 6 — Failure Handling** | **N/A** | No deployment failure encountered yet; stopped cleanly at the authentication/tooling boundary. |
| **Phase 7 — Deliverables** | **PASS** | All 5 required documents created with actual measured status and zero fabricated URLs or test results. |

---

## Phase 1 — Account Eligibility & Tooling Check

Executed checks:
- `list_plugin_accounts`: **`No installed plugins declare account sign-ins.`**
- Local CLI availability:
  - `gcloud`: `NOT_FOUND`
  - `vercel`: `NOT_FOUND`
  - `railway`: `NOT_FOUND`
  - `agy`: `NOT_FOUND`
  - `docker`: `NOT_FOUND`
  - `git`, `node`, `npm`, `python`: installed and working.
- Marketplace check:
  - `antigravity-plugins-official/plugin/google-cloud-developer` — **available, NOT installed**.
  - `antigravity-plugins-partners/plugin/vercel-plugin` — **available, NOT installed**.

Documented Google Cloud Starter Tier rules (not yet tested against your live account):
- Requires an eligible **personal Google Account** (not Workspace/Edu) and acceptance of Starter Tier Additional Terms of Service.
- Provisions **1 Google-managed project per account** with **no Cloud Billing account and no credit card**.
- Up to **10 live Cloud Run apps**, **max 1 container instance per service**, scales to zero when idle, **single supported region**, free managed subdomains (no custom domains).
- **Important limitation:** Google Cloud Starter Tier **does NOT include Secret Manager**, IAM editing, custom VPC connectors, or arbitrary API enablement. Standard plaintext Cloud Run environment variables must be verified in the Antigravity Apps UI before deploying.
- **Reliance Jio 18-month Google AI Pro note:** Per `antigravity.google/docs/plans.md`, promotional/partner Google AI Pro subscriptions carry lower quotas and restrict flagship models (`Gemini 4 Neon` / `Carbon`) while keeping `Gemini 4 Hydrogen` available on all plans. Actual Starter Tier provisioning on your Jio-linked personal account must be verified interactively via the official Antigravity Apps connection flow — **never** by manually creating a standard Google Cloud project (which triggers Cloud Billing prompts).

---

## Phase 2 — Repository Audit Results

Every check below was verified directly against the workspace source files:

| Check | Status | Evidence |
| :--- | :--- | :--- |
| Uvicorn binds `0.0.0.0` | **PASS** | `Dockerfile` line 32: `exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-7860} --workers 1` |
| Respects `PORT` env var | **PASS** | `${PORT:-7860}` with `ENV PORT=7860` default. |
| Single worker | **PASS** | `--workers 1` preserves coherence of in-memory `rate_limiter`, `RevokedToken` cache, `TrackingHub`, and `ObservabilityHub`. |
| Non-root container user | **PASS** | `Dockerfile` creates `uid 1000` (`USER user`). |
| Container healthcheck | **PASS** | Python stdlib `HEALTHCHECK` calling `http://127.0.0.1:${PORT}/health`. |
| Local `/health` live check | **PASS** | `{"status":"ok","service":"Twiggy Genie","version":"1.0.0","restaurants":120,"dishes":3000,"llm_provider":"gemini","mcp_endpoint":"/mcp","mcp_tools":["search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"]}` |
| Production requires PostgreSQL & rejects SQLite | **PASS** | `backend/app/config.py:130-154` raises `ValueError` if `ENVIRONMENT=production` and `DATABASE_URL` is empty or starts with `sqlite`. |
| Production requires `JWT_SECRET_KEY` (>= 32 chars) | **PASS** | `backend/app/config.py:143-154` raises `ValueError` if unset or `< 32` chars in production. |
| Neon pooled PostgreSQL compatibility | **PASS** | `backend/app/config.py:86-93` normalizes `postgres://` / `postgresql://` to `postgresql+psycopg://`; `backend/app/database.py:37-51` sets `prepare_threshold=None`, `pool_pre_ping=True`, `pool_size=3`, `max_overflow=5`, `pool_recycle=1800`. |
| Idempotent database seeding | **PASS** | `backend/app/services/seed.py:36-45` uses `SELECT pg_advisory_xact_lock(728194021)` on PostgreSQL and skips insertion once `>= 120` restaurants and `>= 3000` dishes exist. |
| Dataset present in repo | **PASS** | `dataset/twiggy_genie_v1/` contains `restaurants.json`, `dishes.json`, `intents.json`, CSVs, and `README.md`. |
| SQLite / `.env` excluded from Docker & Git | **PASS** | `.dockerignore` excludes `.env`, `.env.*`, `*.db*`, `frontend/node_modules`, `frontend/dist`, `backend/tests`; `git ls-files` confirmed **0** tracked `.env` or `*.db*` files. |
| Secrets read only from env | **PASS** | Root `.env` contains `DATABASE_URL` (local SQLite), `JWT_SECRET_KEY` (len 39), `GEMINI_API_KEY` (len 53), `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-4-hydrogen`. **No values printed or logged.** |
| Frontend has zero hardcoded `localhost`/`127.0.0.1` | **PASS** | Recursive scan of `frontend/src/**/*.{ts,tsx}` returned **0** matches; only `import.meta.env.VITE_API_BASE_URL` in `frontend/src/services/api.ts:16`. |
| SPA routing config for Vercel | **PASS (with note)** | `frontend/vercel.json` has `/(.*) -> /index.html` rewrite. Set Vercel **Root Directory** to `frontend` (no root-level `vercel.json`). |
| MCP Streamable HTTP compatibility | **PASS** | `backend/app/mcp/server.py:600-603` uses `streamable_http_path="/mcp"`, `stateless_http=True`, `json_response=True`. Starlette route avoids `307` redirect on `POST /mcp`. |
| SSE streaming headers | **PASS** | `monitoring.py`, `tracking.py`, and `agent.py` all return `media_type="text/event-stream"`, `Connection: keep-alive`, `X-Accel-Buffering: no`. `tracking.py` emits `: keep-alive` every 15s. |

---

## Blockers Preventing Deployment Right Now

1. **No authenticated cloud connection in this session:** Neither the **Google Cloud Developer** plugin nor **Vercel** plugin is installed/signed in, and neither `gcloud` nor `vercel` CLI is installed locally.
2. **Unverified Starter Tier eligibility & env-var UI:** Your Jio-linked personal Google account must complete the official Antigravity Apps / Google Cloud Starter Tier connection flow to verify:
   - Whether Starter Tier provisions without a credit card / paid billing account.
   - Which region is assigned (vs. Neon Singapore).
   - Whether custom plaintext env vars (`DATABASE_URL`, `JWT_SECRET_KEY`, `GEMINI_API_KEY`, `CORS_ORIGINS`, etc.) are supported without Secret Manager.
3. **Neon PostgreSQL `DATABASE_URL` not set in workspace:** Root `.env` currently uses local SQLite. You must paste your Neon Singapore pooled connection string directly into the hosting platform's environment-variable settings (do **not** paste secrets into chat).
4. **Uncommitted local changes on `main`:** 29 modified files and untracked source files (including `tracking.py`, `rate_limit.py`, `LandingPage.tsx`, `OrderTrackingView.tsx`, etc.) are ahead of `origin/main` (`540a9e6`). Any Git-connected deploy (Vercel, Railway, Cloud Build from GitHub) will deploy stale code until you review and approve committing & pushing `main`.

---

## Actual Costs & Billing Safeguards

- **Cloud billing accounts linked:** `0`
- **Paid cloud projects created:** `0`
- **Credit cards entered:** `0`
- **Actual cost incurred:** `$0.00`
- Local dev servers remain running safely at `http://127.0.0.1:5173/` and `http://127.0.0.1:8000` (not modified).

---

## Required User Actions to Unblock Phases 3–5

1. **Connect Google Cloud (no card / no paid billing):** Install the **Google Cloud Developer** plugin (or open the official **Antigravity Apps** deploy flow in the UI), sign in with your personal Jio-linked Google account, and **stop immediately** if a card or Cloud Billing account is requested.
2. **Report back from the connection screen:**
   - Eligible for Starter Tier? (Yes / No + exact message)
   - Assigned region
   - Can custom env vars be added to Cloud Run apps on Starter Tier?
3. **Connect Vercel Hobby** (optional, recommended for frontend) or confirm deploying the frontend via Antigravity Apps.
4. **Approve Git commit/push** (or choose direct CLI/source upload) so the deployed app includes all latest Phase 1–3, Live Tracking, Landing Page, and Post-Audit Sprint code (excluding `.env`, `*.db*`, and scratch files).
5. **Fallback if Starter Tier blocks Jio or custom env vars:** Deploy backend to **Railway** (free/trial, Singapore `asia-southeast1`, supports Dockerfile + custom env vars) + **Vercel Hobby** (frontend) + existing **Neon PostgreSQL (Singapore)**.

