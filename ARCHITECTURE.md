# Twiggy Genie — System Architecture

## 1. Overview

Twiggy Genie centers on a **single source of truth** commerce backend (`backend/app/services/commerce.py`). Three surfaces enforce the exact same authentication, ETA math, confirmation security, and safety rules:

1. **Commerce & Tracking REST API** (`/api/*`) — FastAPI + SQLAlchemy (PostgreSQL / Neon & SQLite portable)
2. **Authenticated MCP Server** (`/mcp`) — Official MCP Python SDK (`mcp 2.x` `MCPServer`) over Streamable HTTP with Bearer JWT authentication
3. **Customer Web App & Genie Agent** (React/Vite/TS/Tailwind + `/api/agent/*` SSE) — Invokes the exact same 8 MCP tool functions

```mermaid
flowchart LR
    U[Customer Web App] --> REST[FastAPI REST API /api/*]
    U --> SSE[Genie Agent /api/agent/chat/stream]
    U --> TRK[Tracking SSE /api/orders/id/tracking/stream]
    EXT[External MCP Clients] --> MCP[Authenticated MCP Server /mcp]

    SSE --> GENIE[Genie Orchestrator]
    GENIE --> TOOLS[8 MCP Tools Layer]
    MCP --> AUTH[Bearer JWT Middleware]
    AUTH --> TOOLS

    TOOLS --> SVC[Unified Commerce Service]
    REST --> SVC
    TRK --> TRKSVC[Delivery Tracking Service]

    SVC --> GUARD[Safety Guardrails]
    SVC --> ETA[Deterministic Haversine ETA]
    SVC --> DB[(PostgreSQL / SQLite)]
    TRKSVC --> DB
```

## 2. Frontend Architecture

- **Unified Light Design System (`index.css`):** Warm cream (`#FFFBF5` / `#FFF4EA` alternating bands), white cards with soft two-layer shadows (`.card-elevated`), `#ECE4D8` borders, `#14151A` text, and orange `#FF5A1F` primary buttons (`#E04610` hover, `.btn-orange`). Meaningful status colors are preserved (green veg mark, red non-veg mark, red allergy/error warnings). Animations respect `prefers-reduced-motion`.
- **Public Landing (`/`):** `LandingPage.tsx` with `FloatingFoodHero` (`components/ui/hero-section-7.tsx`), dark-gradient-free bright photo cards with bottom-45% scrims (`.photo-bottom-scrim`), 6-city strip, Popular Categories, Featured Restaurants, plain-language 3-point safety section (*Your diet is respected*, *Your allergies are checked*, *Nothing is ordered until you confirm*), and skippable `<2s` inline-SVG `BurgerStackIntro.tsx` (`sessionStorage`, error boundary, 2.3s hard unmount).
- **Auth (`AuthModal.tsx`):** Two-column desktop layout (compact mobile food header) with **Quick Start** (default tab calling `POST /api/eval/token`, note *"No password needed. Pick your preferences and start ordering."*, **Allergies** selector, **Start ordering** button), **Sign In**, and **Create Account**.
- **Customer Navigation:** `Home`, `Explore`, `My Orders`, `Profile`, plus `Ask Genie` shortcut. Plain customer-facing copy across customer screens; internal tool activity stays visible in chat with friendly labels (`ToolTracePanel.tsx`).
- **Chat Reliability & iOS Safari Compatibility (`App.tsx`, `services/api.ts`):**
  - `OrderTrackingView` is lazy-loaded via `React.lazy()` + `<Suspense>`, reducing initial JS from `1,505.49 kB` to `334.35 kB` (`91.88 kB` gzipped) and CSS from `160.55 kB` to `73.86 kB`.
  - REST requests time out after `20s` (`DEFAULT_REQUEST_TIMEOUT_MS`); SSE chat enforces `50s` overall timeout (`CHAT_OVERALL_TIMEOUT_MS`) and `25s` read-stall timeout (`CHAT_READ_STALL_TIMEOUT_MS`), falls back to `POST /api/agent/chat` if `res.body?.getReader` is unavailable, and emits an explicit error on unexpected EOF.
  - `localStorage` access is wrapped in `try/catch`, `makeClientRequestId()` falls back safely when `crypto.randomUUID` is missing, and viewport layout uses `h-screen h-dvh`.
  - Retrying a failed turn reuses the same `client_request_id`. If any mutating tool (`add_to_cart`, `place_order`, `cancel_order`) succeeded before the failure (`mutation_seen`), Retry is withheld and the app refreshes the cart instead of risking a duplicate mutation.
- **Order Tracking (`#track/<order_id>`):** `OrderTrackingView.tsx` using **Leaflet** + **OpenFreeMap `liberty`** vector style (`https://tiles.openfreemap.org/styles/liberty` via `maplibre-gl` + `@maplibre/maplibre-gl-leaflet`), with automatic fallback to **OpenStreetMap** raster tiles (`https://tile.openstreetmap.org/{z}/{x}/{y}.png`) on style error or 6s load timeout.
  - Displays labeled non-overlapping pins (`<Restaurant Name>`, `Courier`, `Home`), placing `Courier` at `Home` when `DELIVERED`.
  - Builds popups with DOM nodes and `textContent` (`makePopupNode()`) for both `bindPopup` and `setPopupContent` to prevent XSS.
  - Fits all three markers on load/resize (`invalidateSize()` + `ResizeObserver`) with a **Recenter** button, a simplified status/ETA/timeline layout, a single small **Demo simulation** label, and the instruction: *"Tap Start demo to watch the courier move along the route, or Step to move one stop at a time."*
- **Protected Developer Routes (`#dev/mcp`, `#dev/live`):** `McpInspectorView.tsx` and `LiveTestingView.tsx`, gated on `user.role in {"developer", "admin"}` (`403 · Developer Access Required` for customers).

## 3. Database Schema (`app/models/entities.py`)

Portable across PostgreSQL (Neon pooler compatible via `prepare_threshold=None`) and SQLite (WAL mode + foreign keys):

- `users`: `email`, `password_hash` (`bcrypt`), `city`, `lat`, `lng`, `address`, `diet`, `allergens`, `budget`, `role` (`customer|developer|admin|courier`), `is_eval_user`
- `restaurants`: `R001`–`R120`, verbatim `description` (untrusted data), `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`
- `dishes`: `D0001`–`D3000`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, nullable `allergens`, `price`, `prep_minutes`, `rating`
- `cart_items`: unique `(user_id, dish_id)`, single-restaurant rule, explicit `replace_cart`
- `order_confirmations`: `cfm_<urlsafe32>`, bound to `user_id`, SHA-256 `snapshot_hash`, `expires_at`, `used_at`, `requires_high_value_confirm`
- `orders`, `order_items`, `order_status_events`: immutable order snapshot, `delivery_partner_id`, `delivery_partner_name`, lifecycle events
- `delivery_locations`: `order_id`, `partner_id`, `lat`, `lng`, `source` (`LIVE_GPS` | `DEMO_SIMULATION`), `recorded_at`
- `revoked_tokens`: `jti`, `user_id`, `expires_at`, `revoked_at` (immediate logout revocation synced across REST, `/mcp`, and tracking SSE streams via `_is_stream_token_valid()`)
- `chat_sessions`, `chat_messages`: multi-turn conversation history and `context_state` (persisted `city`, `budget`, `cuisine`, `requested_jain`, `excluded_terms`, `pending_query`, `pending_cuisine`, `pending_wants_mutation`, `last_added_dish_id`, `last_recommended_dishes`, `pending_confirmation_id`)
- `monitoring_runs`, `monitoring_events`: user-isolated redacted observability log for SSE replay

`init_db()` runs `Base.metadata.create_all()` plus idempotent additive column upgrades (`_ensure_schema_columns`).

## 4. Production Hosting (Vercel Services + Neon PostgreSQL)

- **Root config:** `vercel.json` defines `services.frontend` (`frontend/`, Vite) and `services.backend` (`backend/`, FastAPI `app.main:app`, Fluid Compute `300s` maxDuration, `regions: ["sin1"]` co-located with Neon PostgreSQL in Singapore).
- **Path-preserving rewrites:** `/api/*`, `/mcp`, `/mcp/*`, `/health`, `/docs`, `/redoc`, and `/openapi.json` route to `backend`; all other paths route to `frontend`.
- **Database seeding:** `dataset/twiggy_genie_v1/` sits outside `services.backend.root`, so Neon PostgreSQL is seeded **once** via `python backend/scripts/seed_db.py` (idempotent, `pg_advisory_xact_lock(728194021)`) and production runs with `AUTO_SEED=false`.
- **Serverless limitations:** `_idempotency_cache`, `TrackingHub`, `_ObservabilityHub`, and `rate_limiter` are process-local in memory (SSE events replay from Neon on reconnect via `after_id` / `Last-Event-ID`). Background daemon threads (`start_demo_simulation` `action: "start"`, background eval runs) may pause after an HTTP response completes on Vercel Functions; synchronous `action: "step"` demo updates and single-turn `/api/agent/chat` persist cleanly.

## 5. Gemini & Modular LLM Integration (`app/agent/llm_provider.py`)

- Supports **Gemini** (`gemini-flash-lite-latest` primary with `gemini-3.5-flash-lite` failover via `LLM_FALLBACK_MODELS`), **OpenAI**, **Anthropic**, and deterministic **`local_rule_engine`**.
- Uses bounded exponential backoff with jitter for HTTP `429`, `500`, and `503` (`GEMINI_MAX_RETRIES=2`, `GEMINI_BASE_BACKOFF_SECONDS=1.2`, `GEMINI_MAX_BACKOFF_SECONDS=20.0`), honors `Retry-After`, fails over on `404`/`429`/`500`/`503` or `timeout`/`retry_after_exceeds_limit`, and uses `GEMINI_CONNECT_TIMEOUT_SECONDS=10.0`, `GEMINI_READ_TIMEOUT_SECONDS=18.0`, `GEMINI_TURN_DEADLINE_SECONDS=40.0`.
- Backend chat SSE (`app/routers/agent.py`) adds a hard wall-clock deadline (`CHAT_STREAM_DEADLINE_SECONDS = 45.0`) so streams terminate with `event: error` instead of looping on `: keepalive`, plus a bounded thread-safe FIFO idempotency cache (`512` entries, `600s` TTL, keyed by `(user_id, client_request_id)`).
- Compacts tool payloads (`_compact_tool_result_for_llm()` — concise field names, capped lists) and tracks real token counts and estimated cost (preserving partial tokens/cost on mid-loop failure).
- **Mutation safety:** If a mutating tool (`add_to_cart`, `place_order`, `cancel_order`) succeeded before a mid-turn LLM failure, it never retries or falls back into duplicate mutations.
- **Strict attribution:** Fallbacks are explicitly flagged (`fallback_used=True`, `fallback_reason`) and never counted as live Gemini successes.
- **Agentic slot, Jain & price-grounding handling (`app/agent/genie.py`):**
  - Persists chat-stated allergies (`extract_chat_allergens()`) straight into `user.allergens` before LLM/tool calls; answers recall questions directly from `user.allergens`.
  - Tracks `session.context_state["requested_jain"]` and enforces `jain_friendly` hard filtering across `search_restaurants`, `get_menu`, recommendations, and `add_to_cart` even on `nonveg` profiles.
  - Runs `_ground_reply_prices()` so quoted dish prices match actual tool results verbatim.
  - Persists dish exclusions (`extract_exclusions()`) in `session.context_state["excluded_terms"]` and enforces them across `_run_tool()`, `commerce.py`, and MCP tools.
  - Parses multi-item orders, group portions, named cart quantity edits, Hinglish cues, and negated open-restaurant discovery.

## 6. Authentication & Authorization

- `bcrypt` password hashing + `PyJWT` (`HS256`, required `sub` and `exp`).
- `POST /api/eval/token` creates a fresh isolated user per call.
- **Developer access (hardened in `aeccd57`):** Registering or logging in **never** self-elevates a user from `DEVELOPER_EMAILS` (`backend/app/routers/auth.py` always assigns `role="customer"` on registration; `DEVELOPER_EMAILS` in `config.py` is unused). Developer/admin roles must be seeded or promoted directly in the database.
- `POST /api/monitoring/runs/start` requires `current_user.role in {"developer", "admin"}` (`403` otherwise); `#dev/mcp` and `#dev/live` enforce the same role check in `App.tsx`.
- Production startup (`ENVIRONMENT=production`) refuses to boot without PostgreSQL `DATABASE_URL` and a `JWT_SECRET_KEY` of at least 32 characters.
- Cross-user cart, confirmation, order, tracking, and monitoring accesses return `403`.

## 7. Cart, Confirmation & Order Lifecycle

- Single-use confirmation flow: `preview_order()` validates cart/diet/allergens/open status/budget and writes a SHA-256 snapshot-bound `confirmation_id`. `place_order()` atomically verifies ownership, expiry, unused status, live cart hash, revalidates safety, and consumes the token once via conditional SQL `UPDATE`.
- Concurrent cart adds are serialized with a 64-stripe lock plus `FOR UPDATE` and distinct-restaurant flush checks (`services/commerce.py`).
- Orders above ₹2,000 require `confirm_high_value=true`.
- Core 5-state order lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` or `CANCELLED`) maps deterministically onto 7 customer tracking stages. Cancelled orders cannot be reactivated (`FOR UPDATE` + conditional `UPDATE`).
- **Live GPS vs Demo Simulation:** `POST /api/orders/{id}/location` enforces partner authentication (`X-Delivery-Api-Key` or assigned `courier`/`driver`/`admin`/`developer` JWT), coordinate bounds, timestamp freshness, partner identity, order assignment, and non-terminal status, storing `LIVE_GPS`. Demo controls (`POST /api/orders/{id}/tracking/demo`) always store `DEMO_SIMULATION` and reject orders with active live GPS via `has_live_gps_courier()` (`409`).
- Tracking SSE checks `_is_stream_token_valid(jti, exp)` so streams close immediately on logout or token expiry.

## 8. Safety Guardrails (`app/guardrails/safety.py`)

- **Diet:** strict `veg`, `jain` (`jain_friendly==True`), `eggetarian`, `nonveg`; missing/unknown metadata rejected conservatively.
- **Allergens:** canonical alias normalization (including dairy derivatives such as `paneer`, `curd`, `dahi`, `yogurt`, `malai`, `ghee`, `butter`, `khoya`, `lassi`, `raita`, `kheer`, `rasmalai`, `gulab_jamun`, `doodh` + Hindi terms), capped at `MAX_ALLERGENS=32` / `MAX_ALLERGEN_LEN=64` with set deduplication; rejects `None`, uncertainty tokens (`unknown`, `may_contain`, `traces`, `n/a`, `?`), and allergen keywords hidden in `dish_name` (plus optional `dish_description`), ignoring explicit negations (`peanut-free`).
- **Exclusions:** general `check_dish_exclusions()` / `compile_exclusion_patterns()` (capped at `MAX_EXCLUSIONS=20` / `MAX_EXCLUSION_LEN=40`) blocks user-excluded terms (`no X`, `without X`, `X nahi chahiye`, `bina X`) across search, menu, cart, preview, and placement.
- **Budget:** enforced across cart preview/placement; Genie never silently passes `override_budget=True`.
- **Prompt Injection & Secret Exfiltration:** untrusted descriptions sanitized and excluded from search matching; Genie refuses prompt/API-key/credential extraction requests without invoking tools.

## 9. Monitoring & Reproducible Evaluation

- `app/observability/` persists redacted events (API keys, JWTs, confirmation IDs scrubbed via `redact_sensitive()`) and streams them over authenticated SSE with `Last-Event-ID` / `?after_id=` replay deduplication.
- `app/observability/runner.py` rejects null characters in `model`/`group_name` and always releases `_EVAL_LOCK` if startup fails.
- `scripts/run_eval.py` runs isolated temporary-DB evaluations separating results strictly into:
  - **A. Local rule engine**
  - **B. Live Gemini (verified, non-fallback)**
  - **C. Failed / fallback Gemini requests**

## 10. Deterministic ETA Model (`app/services/eta.py`)

```text
straight_km    = Haversine(restaurant.lat, restaurant.lng, user.lat, user.lng)
road_km        = straight_km * 1.25
travel_minutes = clamp(4 + ceil(road_km / 0.4), 5, 75)
ETA            = prep_minutes + travel_minutes
```

## 11. Trade-offs

1. **Safety in backend code vs. the prompt**
   - **What I chose:** Enforce diet, allergen, exclusion, payable-total budget, full ETA, prompt-injection sanitization, and confirmation rules in Python (`guardrails/safety.py`, `services/commerce.py`, `agent/genie.py::_run_tool`), treating the LLM prompt as guidance only.
   - **What it costs:** Extra maintenance and stricter regex/filter logic (e.g., curly-apostrophe normalization and keeping dish metadata in session state), plus occasional conservative rejections when metadata is missing.
   - **What I'd do next:** Move ingredient/allergen taxonomies and structured policy rules into a versioned database table with clear override workflows for verified restaurant kitchens.

2. **Gemini with a local fallback engine**
   - **What I chose:** Use Google Gemini (`gemini-flash-lite-latest` with `gemini-3.5-flash-lite` failover) for natural-language tool calling and fall back transparently to a deterministic Python rule engine (`_run_local_agent`) when Gemini times out or hits `429`/`500`/`503`.
   - **What it costs:** Two orchestration paths to keep in sync (every new rule—payable budget, full ETA, replace-cart handling, dish-card filtering—must hold on both), and the local engine handles freeform phrasing less gracefully than an LLM.
   - **What I'd do next:** Move Gemini to a paid tier or queued worker with proper rate budgets, shrink the local fallback to a clean degraded-mode handler, and keep the two paths tested against one shared contract suite.

3. **In-memory state on serverless**
   - **What I chose:** Keep `_idempotency_cache`, `TrackingHub`, `_ObservabilityHub`, and `rate_limiter` in Python process memory while persisting orders, confirmations, revoked tokens, chat history, and monitoring events in Neon PostgreSQL.
   - **What it costs:** On Vercel Functions, cold starts or horizontal scaling split memory across instances—so idempotency deduplication, rate limits, and live SSE fan-out are only consistent within a single warm instance (SSE clients rely on `after_id`/`Last-Event-ID` DB replay).
   - **What I'd do next:** Back idempotency keys, rate limiting, and SSE pub/sub with a shared store (e.g., Redis/Upstash or PostgreSQL `LISTEN/NOTIFY` / idempotency table).

4. **Simulated delivery tracking**
   - **What I chose:** Label web tracking honestly as `DEMO SIMULATION`, drive courier movement from deterministic interpolated coordinates (`Start demo` or `Step`), and keep a separate authenticated `LIVE_GPS` endpoint (`POST /api/orders/{id}/location`) that refuses demo overwrites with `409`.
   - **What it costs:** Customers don't get real courier GPS or live traffic routing, and background daemon threads (`action: "start"`) can pause after an HTTP response finishes on Vercel Functions—requiring synchronous `Step` ticks in serverless mode.
   - **What I'd do next:** Move simulation playback to a durable scheduled job/queue and integrate a real courier telemetry stream plus road-network routing (OSRM/Mapbox) instead of Haversine × 1.25.

5. **Confirmation ID proves a preview, not human approval**
   - **What I chose:** Generate a single-use, expiring, SHA-256 snapshot-bound `confirmation_id` in `preview_order()`, verify it atomically in `place_order()`, and block Genie's `place_order` tool call unless the user's message is a standalone confirmation without cart-modification intent.
   - **What it costs:** A direct MCP client (or compromised agent) that calls `preview_order()` and immediately calls `place_order()` with the returned `confirmation_id` can satisfy the backend check without proving a human actually approved the purchase.
   - **What I'd do next:** Require an out-of-band human approval step—such as a short-lived signed token or OTP issued only by a user-facing UI click/passkey (WebAuthn)—before `place_order()` can consume a high-value or external-client confirmation.
