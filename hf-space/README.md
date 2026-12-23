---
title: Twiggy Genie API & MCP Server
emoji: 🍲
colorFrom: orange
colorTo: red
sdk: docker
app_port: 7860
pinned: false
short_description: FastAPI commerce API and authenticated Streamable HTTP MCP server
---

# Twiggy Genie — Backend & MCP Server

Authenticated FastAPI Commerce API, Genie conversational agent, and remote **Streamable HTTP MCP Server (`/mcp`)** for **Twiggy Genie**.

## Required Hugging Face Space Secrets

Configure these under **Settings → Variables and secrets** (never commit secrets):

- `DATABASE_URL` — Neon PostgreSQL connection string (`postgresql://...?sslmode=require`)
- `JWT_SECRET_KEY` — Strong persistent secret (at least 32 characters)
- `CORS_ORIGINS` — Exact deployed Vercel frontend URL (e.g. `https://twiggy-genie.vercel.app`)

Optional Variables/Secrets:

- `ENVIRONMENT` — `production` (default in Dockerfile)
- `AUTO_SEED` — `true` (default)
- `LLM_PROVIDER` — `auto` | `openai` | `gemini` | `anthropic` | `local`
- `LLM_MODEL` — optional model override
- `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` — optional live LLM credentials

## Key Endpoints

- `GET /health` — Health & seed verification (`restaurants: 120`, `dishes: 3000`)
- `POST /api/eval/token` — Creates isolated evaluation user & returns `{"token": "..."}`
- `POST /mcp` — Authenticated Streamable HTTP MCP endpoint (`Authorization: Bearer <token>`)
- `GET /docs` — OpenAPI / Swagger UI

## Registered MCP Tools (8)

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`
