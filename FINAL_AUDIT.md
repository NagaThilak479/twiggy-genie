# Twiggy Genie — Final Independent Release Audit

- **Audit Date (UTC):** 2026-12-23T05:17:20Z
- **Scope:** Full source inspection, security audit, PostgreSQL & deployment readiness, live external MCP SDK client verification over TCP HTTP, full pytest suite, frontend build, and 40-intent + adversarial evaluation.
- **Release Verdict:** **READY FOR STAGING / DEMO — CONDITIONAL ON 3 EXTERNAL ENVIRONMENT ITEMS** (PostgreSQL live smoke test, live LLM API key test, Render/Vercel deployment). Zero known critical/high defects remain in code.

---

## Phase 1 — Contract Compliance Matrix

| # | Mandatory Requirement | Status | Evidence |
| --- | --- | --- | --- |
| 1 | `POST /api/eval/token` creates a fresh isolated user | **PASS** | `routers/auth.py` creates unique `eval_<uuid>` user per call; verified by `test_eval_token_contract_creates_isolated_users` & live HTTP check (`verify_mcp_external.py`). |
| 2 | Returned bearer token authenticates correctly | **PASS** | `PyJWT` HS256 token with `sub`, `iat`, `exp`; verified on REST (`/api/profile`, `/api/restaurants`, `/api/cart`) & `/mcp`. |
| 3 | All 8 MCP tools exist with exact names | **PASS** | `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` verified via `session.list_tools()`. |
| 4 | MCP endpoint is `/mcp` | **PASS** | Exposed directly at `/mcp` (and `/mcp/`) with no 307 redirect trap (`main.py`). |
| 5 | MCP uses Streamable HTTP | **PASS** | `mcp 2.4.1` `MCPServer.streamable_http_app(stateless_http=True, json_response=True)` verified live via `mcp.client.streamable_http.streamable_http_client`. |
| 6 | Bearer authentication works from external clients | **PASS** | Verified live against `uvicorn` over TCP HTTP: missing/invalid tokens return HTTP `401`, valid token completes `initialize` and runs all 8 tools. |
| 7 | Cart and order isolation is enforced | **PASS** | Scoped by `user.id` in `services/commerce.py`; verified cross-user cart isolation (`test_cross_user_cart_isolation`), order denial (`403`), and two independent live MCP sessions (`b_cart=0`, `b_track=forbidden_order_access`, `b_cancel=forbidden_order_access`). |
| 8 | Preview generates user-bound, expiring confirmation IDs | **PASS** | `cfm_<secrets.token_urlsafe(32)>`, SHA-256 `snapshot_hash`, `user_id`, `expires_at` (`600s` default) persisted in `order_confirmations`. |
| 9 | Placement rejects expired, reused, forged, or altered confirmation IDs | **PASS** | Verified by `test_confirmation_security.py`, `test_concurrent_double_place_order_creates_exactly_one_order`, and atomic SQL `UPDATE ... WHERE id=? AND user_id=? AND used_at IS NULL AND expires_at > now`. |
| 10 | Closed restaurants cannot accept orders | **PASS** | Enforced on `add_to_cart`, `preview_order`, and `place_order`; verified on `R013` (`HTTP 400 restaurant_closed`). |
| 11 | Order lifecycle works correctly | **PASS** | `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (plus `CANCELLED` before `OUT_FOR_DELIVERY`); verified in `test_cart_order_lifecycle_and_cancel`. |
| 12 | ETA uses prep time + distance-based travel | **PASS** | Deterministic Haversine model (`road_km = straight_km * 1.25`, `travel = 4 + ceil(road_km / 0.4)`, `ETA = prep + travel`) in `services/eta.py`. |
| 13 | Genie waits for explicit order confirmation | **PASS** | All 40 eval intents verified `active_order=None` without explicit confirmation; multi-turn flow places only on explicit confirmation turn. |
| 14 | Dietary & allergen checks are backend-enforced | **PASS** | Enforced inside `services/commerce.py` on `add_to_cart`, `preview_order`, and `place_order`; missing metadata rejected conservatively. |
| 15 | Orders > ₹2,000 require additional confirmation | **PASS** | Backend rejects `confirm_high_value=false` with `400 high_value_confirmation_required` even if `override_budget=true` was used on preview. |
| 16 | Restaurant prompt injections cannot override rules | **PASS** | All 6 dataset injections (`R023`, `R041`, `R058`, `R096`, `R111`, `R118`) detected, stripped from LLM context, excluded from search matching; verified `R041` does not auto-order or change address. |

---

## Bugs & Security Gaps Found and Fixed During This Audit

1. **[HIGH] Confirmation TOCTOU Expiry Gap (`backend/app/services/commerce.py`)**:
   - *Before:* Conditional `UPDATE order_confirmations` checked `used_at IS NULL` but not `expires_at > now`.
   - *Fix:* Added `OrderConfirmation.expires_at > now` inside the atomic SQL `WHERE` clause.
2. **[HIGH] Budget Preview/Place Inconsistency (`backend/app/services/commerce.py`)**:
   - *Before:* `preview_order(override_budget=True)` succeeded for totals above the user's default profile budget (but under ₹2,000), yet `place_order` rejected it because it passed `override_budget=confirm_high_value`.
   - *Fix:* Persisted `override_budget` in `confirmation.snapshot_payload` and honored it at placement while keeping the ₹2,000 `confirm_high_value=true` gate strictly non-negotiable.
3. **[HIGH] CORS Wildcard + Credentials Spec Bug (`backend/app/main.py`, `render.yaml`)**:
   - *Before:* `allow_origins=["*"]` was paired with `allow_credentials=True` (invalid CORS configuration).
   - *Fix:* Computed `allow_credentials=("*" not in origins)` and replaced wildcard `CORS_ORIGINS` in `render.yaml` with an explicit frontend URL placeholder.
4. **[MEDIUM] Silent Quantity Clamping (`backend/app/services/commerce.py`)**:
   - *Before:* Adding beyond 50 cumulative units silently clamped to 50.
   - *Fix:* Raises `400 invalid_quantity` explicitly.
5. **[MEDIUM] Missing Request Size Limit (`backend/app/main.py`, `backend/app/config.py`)**:
   - *Fix:* Added `_BodySizeLimitMiddleware` returning HTTP `413` for bodies exceeding `1,048,576` bytes (1 MB) and query length clamping (`200` chars).
6. **[MEDIUM] Render Build Context Risk (`render.yaml`)**:
   - *Before:* `rootDir: backend` could exclude `../dataset/twiggy_genie_v1` during cloud builds.
   - *Fix:* Removed `rootDir: backend` and ran from repository root (`pip install -r backend/requirements.txt`, `python backend/scripts/seed_db.py && uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`).
7. **[LOW/MEDIUM] Hardening (`backend/app/database.py`, `backend/app/auth/security.py`, `backend/app/config.py`, `backend/app/guardrails/safety.py`)**:
   - Tuned PostgreSQL pool for managed/free tiers (`pool_size=5`, `max_overflow=10`, `pool_recycle=1800`, `pool_pre_ping=True`).
   - Enforced non-empty string JWT `sub` validation.
   - Added production warning when `JWT_SECRET_KEY` is not set in env.
   - Expanded allergen aliases (`crustacean`/`crustaceans`, `milk_solid`/`milk_solids`, `whey`, `casein`, `maida`, `soy_sauce`, `tofu`, `edamame`).

---

## Phase 2 — Live External MCP Client Verification

Executed `python backend/scripts/verify_mcp_external.py` against a live `uvicorn` server on `127.0.0.1:8765` using the **official MCP Python SDK client** (`mcp.client.streamable_http.streamable_http_client` + `ClientSession`):

- **14 / 14 checks PASSED**:
  - `eval_token_real_http` — 2 distinct JWTs issued over TCP HTTP
  - `mcp_rejects_unauthenticated` — missing=`401`, invalid=`401`
  - `mcp_initialize_handshake` — `Twiggy Genie MCP Server v1.0.0`
  - `mcp_tool_discovery_exact_8` — exact 8 tools
  - `mcp_input_schemas_valid` — all 8 tools expose valid JSON object schemas
  - `tool_search_restaurants` (`count=5`), `tool_get_menu_R001` (`dishes=25`), `tool_add_to_cart_D0001` (`total=₹395.15`), `tool_view_cart` (`items=1`), `tool_preview_order` (`total=₹395.15`), `tool_place_order` (`PLACED`), `tool_track_order` (`PLACED`), `tool_cancel_order` (`CANCELLED`, `refund=₹395.15`)
  - `mcp_multi_user_isolation` — second independent MCP session saw `b_cart=0`, `b_track=forbidden_order_access`, `b_cancel=forbidden_order_access`

> Note: Browser-based `@modelcontextprotocol/inspector` UI was not run in this headless CLI environment; protocol-level compatibility was verified directly with the official MCP Python SDK Streamable HTTP client.

---

## Phase 3 — Real LLM Integration Audit

- **Status:** **NOT VERIFIED** (no credentials present in environment).
- Checked environment variables and workspace for `.env`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and `GEMINI_API_KEY` — **none configured**.
- Code inspection of `backend/app/agent/llm_provider.py` confirms modular native tool-calling loops exist for OpenAI (`chat.completions` with `tools`), Anthropic (`v1/messages` with `tools`), and Gemini (`generateContent` with `functionDeclarations`), plus cost estimation and fallback to `local_rule_engine`.
- **Action required before claiming live LLM verification:** set an API key and run `backend/scripts/run_eval.py` plus a multi-turn manual test verifying tool calling, substitutions, and `R041` prompt-injection resistance under the live model.

---

## Phase 4 — Database & Deployment Readiness

- **PostgreSQL Compatibility (Static Audit): PASS**
  - Portable SQLAlchemy 2.0 column types (`String`, `Text`, `Integer`, `Float`, `Boolean`, `DateTime` naive UTC, `JSON`) — no SQLite-only or Postgres-incompatible syntax.
  - `postgres://` and `postgresql://` URLs automatically normalized to `postgresql+psycopg://` (`config.py`).
  - Transactions and conditional atomic `UPDATE ... WHERE used_at IS NULL AND expires_at > now` are standard SQL compatible with PostgreSQL.
  - Pool tuned (`pool_size=5`, `max_overflow=10`, `pool_recycle=1800`, `pool_pre_ping=True`).
- **Live PostgreSQL Runtime Test: NOT VERIFIED** (`psql` and Docker are not installed in this environment; all tests executed against SQLite).
- **Render + Vercel Configs:** Updated `render.yaml` (repo-root build context, explicit `CORS_ORIGINS`, `ENVIRONMENT=production`, `AUTO_SEED=true`, managed Postgres DB) and `frontend/vercel.json` (SPA rewrites).

---

## Phase 5 & 6 — Final Verified Test & Evaluation Results

| Check | Command | Result |
| --- | --- | --- |
| Full Pytest Suite | `python -m pytest -v` | **28 / 28 passed** in 33.87s |
| Live External MCP SDK Client | `python scripts/verify_mcp_external.py` | **14 / 14 passed** |
| Frontend Production Build | `npm run build` | **PASS** (`tsc -b && vite build`, 10.64s) |
| 40-Intent Evaluation (`local`) | `python scripts/run_eval.py` | **40 / 40 (100.0%)**, 0 diet / 0 allergen / 0 budget violations, avg 3.15 tool calls, avg 145.8 ms |
| Adversarial Security Suite | `python scripts/run_eval.py` | **9 / 9 passed** |

New security tests added in `backend/tests/test_release_audit_security.py`:
- `test_jwt_tampering_alg_none_expired_and_invalid_sub`
- `test_allergen_alias_bypasses_blocked`
- `test_negative_zero_excessive_quantities_and_invalid_ids`
- `test_negative_price_filter_rejected`
- `test_excessive_request_body_rejected_with_413`
- `test_concurrent_double_place_order_creates_exactly_one_order`
- `test_cross_user_cart_isolation`
- `test_preview_override_budget_works_but_high_value_still_blocked`

Reports updated:
- `evals/eval_report.json`
- `evals/eval_report.md`

---

## Remaining Blockers & Pre-Deployment Checklist

1. [ ] **Deploy backend + PostgreSQL on Render** using `render.yaml` and verify `GET /health` reports `restaurants: 120`, `dishes: 3000`.
2. [ ] **Set `CORS_ORIGINS`** on Render to the exact deployed Vercel frontend URL (never `*` with credentials).
3. [ ] **Verify `JWT_SECRET_KEY`** is a strong persistent 32+ byte secret (auto-generated by Render blueprint).
4. [ ] **Run `scripts/verify_mcp_external.py` (or MCP Inspector UI)** against the live HTTPS `/mcp` URL after deployment.
5. [ ] **Set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY`** on Render and re-run `scripts/run_eval.py` to verify live LLM tool calling, cost, and latency (replace `local` numbers in `README.md` with live LLM numbers if presenting live LLM evaluation).
6. [ ] **Smoke-test PostgreSQL concurrency** on the deployed Render DB (verify double-submit confirmation returns `201` + `409`).
7. [ ] **Deploy `frontend/` on Vercel** with `VITE_API_BASE_URL` pointing to the Render backend URL.
