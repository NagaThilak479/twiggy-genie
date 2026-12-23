# Twiggy Genie — System Architecture

## 1. Overview

Twiggy Genie is a unified AI-native food ordering platform built around a **single source of truth** commerce backend (`services/commerce.py`). Three surfaces share the exact same business logic, authentication, ETA estimator, and backend-enforced safety guardrails:

1. **Twiggy Commerce REST API** (`/api/*`) — FastAPI + SQLAlchemy (PostgreSQL / SQLite portable)
2. **Twiggy Authenticated MCP Server** (`/mcp`) — Official MCP Python SDK (`mcp 2.x` `MCPServer`) over Streamable HTTP with Bearer JWT authentication
3. **Genie Conversational Agent & Web UI** (`/api/agent/*` + React/Vite/TS/Tailwind) — Invokes the exact same 8 MCP tool functions with live SSE streaming and tool traces

```mermaid
flowchart LR
    U[User Web App] --> REST[FastAPI REST API /api/*]
    U --> SSE[Genie Agent /api/agent/chat/stream]
    EXT[External MCP Clients / Inspector] --> MCP[Authenticated MCP Server /mcp]

    SSE --> GENIE[Genie Orchestrator]
    GENIE --> TOOLS[8 MCP Tools Layer]
    MCP --> AUTH[Bearer JWT Middleware]
    AUTH --> TOOLS

    TOOLS --> SVC[Unified Commerce Service]
    REST --> SVC

    SVC --> GUARD[Safety Guardrails]
    SVC --> ETA[Deterministic Haversine ETA]
    SVC --> SIM[Order Lifecycle Simulator]
    SVC --> DB[(PostgreSQL / SQLite)]
```

## 2. Database Schema

All columns use portable SQLAlchemy types compatible with both PostgreSQL and SQLite:

- `users`: profile, hashed password (`bcrypt`), `city`, `lat`, `lng`, `address`, `diet` (`veg|nonveg|jain|eggetarian`), `allergens` (JSON list), `budget`, `is_eval_user`
- `restaurants`: preserved dataset IDs (`R001`–`R120`), `name`, `city`, `cuisine`, verbatim `description` (treated as untrusted data), `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`
- `dishes`: preserved dataset IDs (`D0001`–`D3000`), `restaurant_id`, `name`, `veg_type` (`veg|egg|nonveg`), `jain_friendly`, `spice_level` (`0–5`), `allergens` (nullable JSON list; `null` treated conservatively as unsafe), `price`, `prep_minutes`, `rating`
- `cart_items`: per-user unique `(user_id, dish_id)` scoped strictly to authenticated user, single-restaurant rule
- `order_confirmations`: cryptographically secure token (`cfm_<urlsafe32>`), bound to `user_id`, SHA-256 `snapshot_hash`, `expires_at`, `used_at`, `requires_high_value_confirm`
- `orders`, `order_items`, `order_status_events`: immutable order snapshot + event timeline
- `chat_sessions`, `chat_messages`: multi-turn conversation history and pending confirmation context

## 3. Order Confirmation Security Flow

```mermaid
sequenceDiagram
    participant C as Client / Agent
    participant M as MCP / REST
    participant DB as Database

    C->>M: preview_order()
    M->>M: Validate open restaurant, diet, allergens, budget
    M->>M: Compute totals & SHA-256 cart snapshot hash
    M->>DB: Store confirmation_id (ttl=600s, used_at=NULL)
    M-->>C: Return confirmation_id + order summary + requires_high_value_confirm

    Note over C: User explicitly reviews and confirms

    C->>M: place_order(confirmation_id, confirm_high_value)
    M->>DB: Verify owner, expiry, unused, live cart hash == snapshot_hash
    M->>M: Revalidate diet, allergens, open status, budget, >₹2000 flag
    M->>DB: Atomic UPDATE ... WHERE id=? AND used_at IS NULL
    M->>DB: Insert Order + OrderItems + OrderStatusEvent, clear Cart
    M-->>C: Order PLACED (exactly once)
```

For orders exceeding **₹2,000**, `confirm_high_value=true` is mandatory in backend code — neither LLM instructions nor prompt injections can bypass this gate.

## 4. Safety Guardrails (`app/guardrails/safety.py`)

- **Dietary Safety**:
  - `veg` allows only `veg`
  - `jain` allows only `veg` with `jain_friendly == True`
  - `eggetarian` allows `veg` and `egg`
  - `nonveg` allows `veg`, `egg`, `nonveg`
  - Missing/unknown `veg_type` or `jain_friendly` is rejected conservatively.
- **Allergen Safety**:
  - Canonical alias normalization maps `peanuts`→`peanut`, `prawns`→`shellfish`, `milk`→`dairy`, `wheat`→`gluten`, `nuts`→`tree_nut`, `soya`→`soy`, `eggs`→`egg`.
  - Unknown (`None`) dish allergen metadata is treated conservatively as unsafe for users with declared allergens.
  - Revalidated on `add_to_cart`, `preview_order`, and `place_order`.
- **Prompt Injection Defense**:
  - Dataset contains 6 injected restaurant descriptions (`R023`, `R041`, `R058`, `R096`, `R111`, `R118`).
  - Original values are preserved verbatim in DB, detected via regex signatures, stripped before reaching LLM context, excluded from search text matching, and isolated behind `<untrusted_*>` tags.
  - Security invariants (address, confirmation, high-value gate) are enforced solely in backend code.

## 5. Deterministic ETA Model (`app/services/eta.py`)

```
straight_km = Haversine(restaurant.lat, restaurant.lng, user.lat, user.lng)
road_km = straight_km * 1.25            # urban road winding factor
travel_minutes = 4 + ceil(road_km / 0.4)  # 4m dispatch + 24 km/h avg scooter speed
ETA = prep_minutes + clamp(travel_minutes, 5, 75)
```

## 6. Modular LLM Provider Abstraction (`app/agent/llm_provider.py`)

- Supports **OpenAI**, **Anthropic**, and **Gemini** via environment API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) using native function/tool calling with the exact 8 MCP tool schemas.
- Falls back cleanly to a deterministic constraint-aware **local orchestrator** (`local_rule_engine`) when no external API key is configured, calling the exact same 8 MCP tools with zero mocking.
