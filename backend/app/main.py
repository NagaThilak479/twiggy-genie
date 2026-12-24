"""Twiggy Genie FastAPI entrypoint integrating Commerce API, Genie Agent, and MCP Server."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.mcp.server import TOOL_NAMES, build_authenticated_mcp_app, mcp_server
from app.models.entities import Dish, Restaurant
from app.routers import agent as agent_router
from app.routers import auth as auth_router
from app.routers import commerce as commerce_router
from app.routers import monitoring as monitoring_router
from app.services.seed import seed_database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Build authenticated Streamable HTTP MCP ASGI app once so session_manager is bound
mcp_asgi_app = build_authenticated_mcp_app()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    init_db()
    if settings.auto_seed:
        try:
            with SessionLocal() as db:
                seed_database(db)
        except FileNotFoundError as exc:
            logger.warning("Auto-seed skipped: %s", exc)

    # Run MCP session manager lifecycle so Streamable HTTP works cleanly
    async with mcp_server.session_manager.run():
        logger.info("Twiggy Genie started (LLM provider: %s, MCP tools: %d)", settings.active_llm_provider(), len(TOOL_NAMES))
        yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Twiggy Genie API & MCP Server",
        version=settings.app_version,
        description=(
            "AI-native food ordering platform with Commerce API, authenticated Streamable HTTP MCP server (/mcp), "
            "and conversational Genie agent."
        ),
        lifespan=lifespan,
    )

    origins = settings.cors_origin_list
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        # Per CORS spec, allow_credentials=True cannot be combined with wildcard "*"
        allow_credentials=("*" not in origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Reject excessively large HTTP request bodies (HTTP 413)
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import JSONResponse

    class _BodySizeLimitMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            cl = request.headers.get("content-length")
            if cl is not None:
                try:
                    if int(cl) > settings.max_request_body_bytes:
                        return JSONResponse(
                            {"detail": f"Request body exceeds limit of {settings.max_request_body_bytes} bytes."},
                            status_code=413,
                        )
                except ValueError:
                    return JSONResponse({"detail": "Invalid Content-Length header."}, status_code=400)
            return await call_next(request)

    app.add_middleware(_BodySizeLimitMiddleware)

    @app.get("/", tags=["system"])
    def root():
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "mcp_endpoint": "/mcp",
            "mcp_tools": TOOL_NAMES,
            "docs": "/docs",
        }

    @app.get("/health", tags=["system"])
    def health():
        with SessionLocal() as db:
            rest_count = db.scalar(select(func.count(Restaurant.id))) or 0
            dish_count = db.scalar(select(func.count(Dish.id))) or 0
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "restaurants": rest_count,
            "dishes": dish_count,
            "llm_provider": settings.active_llm_provider(),
            "mcp_endpoint": "/mcp",
            "mcp_tools": TOOL_NAMES,
        }

    app.include_router(auth_router.router)
    app.include_router(commerce_router.router)
    app.include_router(agent_router.router)
    app.include_router(monitoring_router.router)

    # Expose authenticated MCP Streamable HTTP server directly at /mcp (and /mcp/)
    # Using routes avoids Starlette's 307 redirect on POST /mcp -> /mcp/
    app.router.routes.append(
        _make_mcp_route("/mcp", mcp_asgi_app)
    )
    app.router.routes.append(
        _make_mcp_route("/mcp/", mcp_asgi_app)
    )

    return app


def _make_mcp_route(path: str, asgi_app):
    from starlette.routing import Route

    class _RawASGIRoute(Route):
        async def handle(self, scope, receive, send):
            # Rewrite scope path to /mcp so MCPServer's internal route matches cleanly
            new_scope = dict(scope)
            new_scope["path"] = "/mcp"
            await asgi_app(new_scope, receive, send)

    return _RawASGIRoute(path, endpoint=asgi_app, methods=["GET", "POST", "DELETE", "OPTIONS"])


app = create_app()
