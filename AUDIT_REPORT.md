# Twiggy Genie — Complete Website, End-to-End & Hackathon Judging Audit

**Project:** `D:\Accio\twiggy-genie\`  
**Repository:** `https://github.com/NagaThilak479/twiggy-genie.git` (`main`, HEAD `540a9e6` + uncommitted local Phase 1–3 / tracking / landing edits)  
**Audit Date (UTC):** `2026-12-25`  
**Environment:** Windows 11 · Python `3.11.9` · Node `v24.11.1` · FastAPI (`127.0.0.1:8000`) · Vite (`127.0.0.1:5173`) · SQLite (WAL mode) · Docker: `NOT_INSTALLED`

> Zero secrets, API keys, JWTs, or database credentials appear in this report. Only variable names are referenced.

---

## 1. Initial Architecture Inspection

- **Unified backend service layer:** `backend/app/services/commerce.py` backs all three surfaces: FastAPI REST API (`/api/*`), authenticated Streamable HTTP MCP Server (`/mcp`, 8 exact tools), and Genie conversational agent (`/api/agent/*` SSE).
- **Database:** SQLAlchemy 2.0 (`backend/app/database.py`), portable across PostgreSQL (Neon pooler compatible via `prepare_threshold=None`) and SQLite (WAL + FK enforcement). Seeded dataset: `120` restaurants (`R001`–`R120`), `3,000` dishes (`D0001`–`D3000`), `40` intents.
- **Auth & Roles:** `bcrypt` hashing + `PyJWT` (`HS256`, required `sub`/`exp`). `POST /api/eval/token` creates fresh isolated users. `DEVELOPER_EMAILS` assigns `developer` role for `#dev/mcp` and `#dev/live` (`403` for customers).
- **Delivery Tracking:** `services/tracking.py` + `routers/tracking.py` + `OrderTrackingView.tsx` (Leaflet + OpenStreetMap, 7 stages mapped onto the 5-state core order lifecycle, SSE stream, strict separation of `LIVE_GPS` vs `DEMO_SIMULATION`).
- **Configured `.env` variable names (values withheld):** `DATABASE_URL`, `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`, `CONFIRMATION_TTL_SECONDS`, `HIGH_VALUE_ORDER_THRESHOLD`, `ORDER_SIMULATOR_STEP_SECONDS`, `CORS_ORIGINS`, `DATASET_DIR`, `LLM_PROVIDER`, `LLM_MODEL`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `VITE_API_BASE_URL`.

---

## 2. Executive Summary of Results

| Suite / Area | Result | Exact Evidence |
|---|---|---|
| Backend Pytest (single uncombined run) | **PASS** | `93 passed, 0 failed, 0 skipped, 1 warning` (`24.38s`) |
| Frontend TypeScript + Vite Build | **PASS** | `tsc --noEmit` + `vite build` (`3.72s`, `1604` modules, `0` errors) |
| Frontend Dependency Audit (`npm audit --omit=dev`) | **PASS** | `found 0 vulnerabilities` |
| Official MCP SDK External TCP Test (`verify_mcp_external.py`) | **PASS** | `14 / 14` checks passed (`ORD-56000C076BF7` created & cancelled) |
| Full 40-Intent Local Evaluation (isolated temp DB) | **PASS** | `40 / 40` passed, `0` safety violations, `49.5 ms` avg, `9 / 9` adversarial |
| Live Gemini (`gemini-4-hydrogen`) Chrome Demo Turns | **PASS** | `3 / 3` live turns (`12.8s`, `9.4s`, `15.1s`, no fallback) |
| Live Gemini (`gemini-4-hydrogen`) Earlier 2-Intent Eval | **PARTIAL / BLOCKED** | Upstream `503` + `ReadTimeout` (`35s`); safely attributed to Bucket C fallback |
| Live Chrome Customer Journey (`1440×900` + `390×844`) | **PASS** | Landing, Genie, Refusal, Preview, Success Modal, Tracking, Explore, Cart, Orders, Profile, `#dev/*` `403`, `0` JS errors, `0` 404s |
| Docker Image Build | **BLOCKED** | Docker CLI is not installed on this Windows host |
| Live Production Deployment (Neon + HF Spaces + Vercel) | **NOT TESTED** | Production credentials/hosts not exercised |
| Physical Delivery Partner Device GPS | **NOT TESTED** | No physical courier app; backend GPS endpoint verified by pytest + HTTP probes |

---

## 3. Seven-Category Summary

See [JUDGING_SCORECARD.md](./JUDGING_SCORECARD.md) for point-by-point scoring (**89.0 / 100** evidence-backed).

- **Cat 1 — Authentication & Data Model (`9.0 / 10`):** Register/login/JWT/bcrypt/expiration/tampering/SQLi/isolation/persistence verified (`test_auth_and_eval_token.py`, `test_release_audit_security.py`, live probe). Gap: no server-side JWT logout blacklist; live PostgreSQL not tested locally.
- **Cat 2 — Commerce API (`14.5 / 15`):** All endpoints, filters, deterministic ETA, cart qty/remove/clear, single-restaurant rule, `replace_cart` safety, server-authoritative GST/delivery math (`272 + 13.6 + 35 = 320.6` and `544 + 27.2 + 0 = 571.2`), price-tamper rejection, and concurrent double-place atomicity passed. Gap: no live kitchen inventory/stock counts in v1 dataset.
- **Cat 3 — MCP Server (`19.0 / 20`):** Official Python SDK Streamable HTTP over real TCP (`14/14` PASS), Bearer `401` rejection, initialize handshake, exact 8 tools, JSON object schemas, end-to-end execution of all 8 tools, cross-user `forbidden_order_access`. Gap: tested on local TCP, not deployed public URL.
- **Cat 4 — AI Agent Quality (`16.5 / 20`):** `40/40` local rule-engine eval (`49.5 ms`, `0` violations), multi-turn state persistence, item removal/clear, preview rejection, bare-order clarification, cheaper-suggestion vs swap separation; `3/3` live Gemini turns verified in Chrome. Gap: full 40-intent live Gemini eval not completed due to upstream `503`/`ReadTimeout` instability.
- **Cat 5 — Safety & Guardrails (`14.0 / 15`):** `15` adversarial + `3` multi-turn stress tests + `9` eval adversarial tests all PASS (`test_guardrail_stress_15.py`, `test_confirmation_security.py`). Diet, allergen alias/hidden name/uncertainty, budget, ₹2,000 gate, single-use snapshot-bound confirmation, prompt-injection sanitization, secret-exfiltration refusal all enforced at backend boundary. Gap: v1 dataset lacks full ingredient/dish-description metadata.
- **Cat 6 — Evaluation (`8.5 / 10`):** Reproducible isolated temp-DB `run_eval.py` separating Bucket A (local), B (live Gemini), and C (failed/fallback Gemini); `40/40` local JSON/MD reports saved; never counts fallback as live Gemini success. Gap: full 40-intent live Gemini report pending stable upstream API.
- **Cat 7 — Engineering (`7.5 / 10`):** `93/93` pytest, `tsc` + Vite build (`3.72s`), `0` npm vulnerabilities, sub-65ms P95 local API latencies, `5`-user concurrency isolated (`8.21 users/s`), `0` console/404/image errors in Chrome, protected `#dev/*` routes. Gaps: Docker build `BLOCKED`, cloud deployment `NOT TESTED`, no global HTTP rate limiter, `4` minor Explore input `id`/`name` hints (`P3`), real device GPS `NOT TESTED`.

---

## 4. Real GPS vs Demo Simulation Status

| Component | Status | Evidence |
|---|---|---|
| Demo Simulation (`DEMO_SIMULATION`) | **PASS** | Moves smoothly along curved route in Chennai (`48m/10.92km → 34m/9.10km → 0.00km Delivered`), pause/resume works, auto-stops at `7/7`, clearly labeled `DEMO SIMULATION`. |
| Backend GPS Endpoint (`POST /api/orders/{id}/location`) | **PASS** | Unauth `401`, customer `403`, wrong courier/impersonation `403`, invalid coords/timestamps `422`, cancelled/delivered `409`, valid assigned partner/API key stores `LIVE_GPS`. |
| Live Map Synchronization (SSE) | **PASS** | `/tracking/stream` flushes `: connected` immediately, replays with `after_id` deduplication, updates marker & polyline live in Chrome. |
| Real Physical Device GPS | **NOT TESTED** | No physical delivery-partner mobile app connected. |

---

## 5. Performance & Concurrency (`127.0.0.1:8000`, SQLite WAL)

| Operation | Samples | Avg (ms) | P95 (ms) | Errors |
|---|---:|---:|---:|---:|
| `GET /health` | 12 | 2.0 | 6.6 | 0 |
| `GET /api/restaurants` (Chennai, ≤₹350) | 10 | 15.5 | 62.1 | 0 |
| `GET /api/restaurants/R018/menu` | 10 | 3.0 | 4.2 | 0 |
| Cart add → update(2) → delete | 6 | 25.8 | 35.6 | 0 |
| `POST /api/orders/preview` | 8 | 9.0 | 13.3 | 0 |
| 5-user concurrent isolation | 5 | 608.9 total | — | 0 (`8.21 users/s`, `100%` isolated) |

---

## 6. Verdict

**`READY WITH LIMITATIONS`** — Core platform, safety guardrails, MCP server, Genie ordering flow, live UI, and demo tracking are thoroughly verified and ready for hackathon judging, with clearly documented external/environment limitations (Docker CLI absent, cloud deployment unverified, real courier device GPS untested, upstream `gemini-4-hydrogen` intermittent latency/503).
