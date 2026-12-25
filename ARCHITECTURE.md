# Twiggy Genie — System Architecture

## 1. Overview

Twiggy Genie centers on a **single source of truth** commerce backend (`backend/app/services/commerce.py`). Three surfaces enforce the exact same authentication, ETA math, confirmation security, and safety guardrails:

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

- **Public Landing (`/`):** `LandingPage.tsx` with `FloatingFoodHero` and GSAP `DishOrbitCarousel`.
- **Customer Navigation:** Strictly `Home`, `Explore`, `My Orders`, `Profile`, plus `Ask Genie` shortcut.
- **Order Tracking (`#track/<order_id>`):** `OrderTrackingView.tsx` using **Leaflet + OpenStreetMap** with Restaurant, Customer, and smoothly gliding Courier markers (`requestAnimationFrame` lerp), solid completed + dashed remaining route polylines, 7-stage progress timeline, SSE reconnect (`subscribeTrackingSSE`), and explicit **`DEMO SIMULATION`** vs **`LIVE GPS`** badges.
- **Protected Developer Routes (`#dev/mcp`, `#dev/live`):** `McpInspectorView.tsx` and `LiveTestingView.tsx`, gated on `user.role in {"developer", "admin"}` (`403 Access Restricted` for customers).

## 3. Database Schema (`app/models/entities.py`)

Portable across PostgreSQL (Neon pooler compatible via `prepare_threshold=None`) and SQLite (WAL mode + foreign keys):

- `users`: `email`, `password_hash` (`bcrypt`), `city`, `lat`, `lng`, `address`, `diet`, `allergens`, `budget`, `role` (`customer|developer|admin|courier`), `is_eval_user`
- `restaurants`: `R001`–`R120`, verbatim `description` (untrusted data), `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`
- `dishes`: `D0001`–`D3000`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, nullable `allergens`, `price`, `prep_minutes`, `rating`
- `cart_items`: unique `(user_id, dish_id)`, single-restaurant rule, explicit `replace_cart`
- `order_confirmations`: `cfm_<urlsafe32>`, bound to `user_id`, SHA-256 `snapshot_hash`, `expires_at`, `used_at`, `requires_high_value_confirm`
- `orders`, `order_items`, `order_status_events`: immutable order snapshot, `delivery_partner_id`, `delivery_partner_name`, lifecycle events
- `delivery_locations`: `order_id`, `partner_id`, `lat`, `lng`, `source` (`LIVE_GPS` | `DEMO_SIMULATION`), `recorded_at`
- `revoked_tokens`: `jti`, `user_id`, `expires_at`, `revoked_at` (immediate logout revocation synced across REST & `/mcp`, with DB fallback across serverless instances)
- `chat_sessions`, `chat_messages`: multi-turn conversation history and `context_state` (persisted `city`, `budget`, `cuisine`, `pending_query`, `pending_cuisine`, `pending_wants_mutation`, `last_added_dish_id`, `last_recommended_dishes`, `pending_confirmation_id`)
- `monitoring_runs`, `monitoring_events`: user-isolated redacted observability log for SSE replay

`init_db()` runs `Base.metadata.create_all()` plus idempotent additive column upgrades (`_ensure_schema_columns`).

## 4. Production Hosting (Vercel Services + Neon PostgreSQL)

- **Root config:** `vercel.json` defines `services.frontend` (`frontend/`, Vite) and `services.backend` (`backend/`, FastAPI `app.main:app`, Fluid Compute `300s` maxDuration).
- **Path-preserving rewrites:** `/api/*`, `/mcp`, `/mcp/*`, `/health`, `/docs`, `/redoc`, and `/openapi.json` route to `backend`; all other paths route to `frontend`.
- **Database seeding:** `dataset/twiggy_genie_v1/` sits outside `services.backend.root`, so Neon PostgreSQL is seeded **once** via `python backend/scripts/seed_db.py` (idempotent, `pg_advisory_xact_lock(728194021)`) and production runs with `AUTO_SEED=false`.
- **Serverless limitations:** `TrackingHub`, `_ObservabilityHub`, and `rate_limiter` are process-local (events replay from Neon on SSE reconnect via `after_id` / `Last-Event-ID`). Background daemon threads (`start_demo_simulation` `action: "start"`, background eval runs) may freeze after an HTTP response completes on Vercel Functions; synchronous `action: "step"` demo updates and single-turn `/api/agent/chat` persist cleanly.

## 5. Gemini & Modular LLM Integration (`app/agent/llm_provider.py`)

- Supports **Gemini** (`gemini-4-hydrogen` / `gemini-2.0-flash`), **OpenAI**, **Anthropic**, and deterministic **`local_rule_engine`**.
- Uses bounded exponential backoff with jitter for HTTP `429` and `503`, honors `Retry-After`, **fails fast** when server `Retry-After` exceeds the interactive cap (`20s`), and clamps per-call read timeouts to remaining turn deadline (`75s`).
- Tracks real token counts and estimated cost (preserving partial tokens/cost on mid-loop failure).
- **Mutation safety:** If a mutating tool (`add_to_cart`, `place_order`, `cancel_order`) succeeded before a mid-turn LLM failure, it never retries or falls back into duplicate mutations.
- **Strict attribution:** Fallbacks are explicitly flagged (`fallback_used=True`, `fallback_reason`) and never counted as live Gemini successes.
- `build_system_prompt()` injects live cart contents and saved conversation state (read-only) so the LLM maintains accurate multi-turn context without hallucinating dish IDs.

## 6. Authentication & Authorization

- `bcrypt` password hashing + `PyJWT` (`HS256`, required `sub` and `exp`).
- `POST /api/eval/token` creates a fresh isolated user per call.
- `DEVELOPER_EMAILS` env var assigns `role="developer"` on register/login.
- Production startup (`ENVIRONMENT=production`) refuses to boot without PostgreSQL `DATABASE_URL` and a `JWT_SECRET_KEY` of at least 32 characters.
- Cross-user cart, confirmation, order, tracking, and monitoring accesses return `403`.

## 7. Cart, Confirmation & Order Lifecycle

- Single-use confirmation flow: `preview_order()` validates cart/diet/allergens/open status/budget and writes a SHA-256 snapshot-bound `confirmation_id`. `place_order()` atomically verifies ownership, expiry, unused status, live cart hash, revalidates safety, and consumes the token once via conditional SQL `UPDATE`.
- Orders above ₹2,000 require `confirm_high_value=true`.
- Core 5-state order lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` or `CANCELLED`) maps deterministically onto 7 customer tracking stages (`Order confirmed` → `Delivered`).
- **Live GPS vs Demo Simulation:** `POST /api/orders/{id}/location` enforces partner authentication (`X-Delivery-Api-Key` or assigned `courier`/`driver` JWT), coordinate bounds, timestamp freshness (`-24h..+5m`), partner identity, order assignment, and non-terminal status, storing `LIVE_GPS`. Demo controls (`POST /api/orders/{id}/tracking/demo`) always store `DEMO_SIMULATION`.

## 8. Safety Guardrails (`app/guardrails/safety.py`)

- **Diet:** strict `veg`, `jain` (`jain_friendly==True`), `eggetarian`, `nonveg`; missing/unknown metadata rejected conservatively.
- **Allergens:** canonical alias normalization; rejects `None`, uncertainty tokens (`unknown`, `may_contain`, `traces`, `n/a`, `?`), and allergen keywords hidden in `dish_name` (plus optional `dish_description`), ignoring explicit negations (`peanut-free`).
- **Budget:** enforced across cart preview/placement; Genie never silently passes `override_budget=True`.
- **Prompt Injection & Secret Exfiltration:** untrusted descriptions sanitized and excluded from search matching; Genie refuses prompt/API-key/credential extraction requests without invoking tools.

## 9. Monitoring & Reproducible Evaluation

- `app/observability/` persists redacted events (API keys, JWTs, confirmation IDs scrubbed via `redact_sensitive()`) and streams them over authenticated SSE with `Last-Event-ID` / `?after_id=` replay deduplication.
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
