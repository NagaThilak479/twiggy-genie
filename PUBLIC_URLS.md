# Twiggy Genie — Public URLs

**Status:** **NOT DEPLOYED YET** (blocked at Phase 1 — no Google Cloud / Vercel account connected in this session).  
Do **not** substitute local URLs as public URLs.

| Surface | Public URL | Status |
| :--- | :--- | :--- |
| **Frontend (Customer Web App)** | *Pending deployment* | **BLOCKED** |
| **Backend API Base** | *Pending deployment* | **BLOCKED** |
| **Health Endpoint** | *Pending deployment* (`<backend>/health`) | **BLOCKED** |
| **API Docs (Swagger)** | *Pending deployment* (`<backend>/docs`) | **BLOCKED** |
| **MCP Streamable HTTP** | *Pending deployment* (`<backend>/mcp`) | **BLOCKED** |
| **SSE Observability** | *Pending deployment* (`<backend>/api/monitoring/stream`) | **BLOCKED** |
| **SSE Order Tracking** | *Pending deployment* (`<backend>/api/orders/{id}/tracking/stream`) | **BLOCKED** |

## Currently Running Local URLs (Dev Only — Not Public)

- Frontend (Vite dev server): `http://127.0.0.1:5173/`
- Backend (FastAPI + MCP): `http://127.0.0.1:8000`
- Local health check (verified `2026-12-25`): `http://127.0.0.1:8000/health` → `200 OK` (`120` restaurants, `3000` dishes, `8` MCP tools, `llm_provider: "gemini"`)

> Once Phases 3 and 4 succeed, replace the *Pending deployment* entries above with the actual verified HTTPS URLs returned by the host and tested via `production_smoke_test.py` and incognito Chrome.

