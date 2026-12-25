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
from app.routers import tracking as tracking_router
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

    # Lightweight per-IP / per-user sliding-window rate limiter (HTTP 429 + Retry-After)
    import jwt as _pyjwt
    from app.auth.rate_limit import rate_limiter

    def _subject_key(request) -> str:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            raw_tok = auth[7:].strip()
            try:
                pld = _pyjwt.decode(
                    raw_tok,
                    settings.jwt_secret_key,
                    algorithms=[settings.jwt_algorithm],
                    options={"require": ["sub", "exp"]},
                )
                sub = pld.get("sub")
                if isinstance(sub, str) and sub.strip():
                    return f"usr:{sub.strip()}"
            except Exception:
                pass
        return f"ip:{request.client.host if request.client else 'unknown'}"

    def _rate_bucket(request) -> tuple[str, str, int] | None:
        live = get_settings()
        if not live.rate_limit_enabled or request.method == "OPTIONS":
            return None
        path = request.url.path
        if path in {"/api/auth/login", "/api/auth/register", "/api/eval/token"} and request.method == "POST":
            client_ip = request.client.host if request.client else "unknown"
            return ("auth", f"ip:{client_ip}", live.rate_limit_auth_per_minute)
        if path in {"/api/agent/chat", "/api/agent/chat/stream"} and request.method == "POST":
            return ("agent", _subject_key(request), live.rate_limit_agent_per_minute)
        if request.method == "POST" and (
            path == "/api/orders" or path == "/api/orders/preview" or path.endswith("/cancel")
        ):
            return ("orders", _subject_key(request), live.rate_limit_orders_per_minute)
        return None

    class _RateLimitMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            spec = _rate_bucket(request)
            if spec is not None:
                bucket_name, subject, limit = spec
                allowed, remaining, retry_after = rate_limiter.check(f"{bucket_name}:{subject}", limit)
                if not allowed:
                    return JSONResponse(
                        {
                            "detail": "Rate limit exceeded. Please wait before retrying.",
                            "code": "rate_limit_exceeded",
                            "bucket": bucket_name,
                            "retry_after_seconds": retry_after,
                        },
                        status_code=429,
                        headers={
                            "Retry-After": str(retry_after),
                            "X-RateLimit-Limit": str(limit),
                            "X-RateLimit-Remaining": "0",
                        },
                    )
                response = await call_next(request)
                response.headers["X-RateLimit-Limit"] = str(limit)
                response.headers["X-RateLimit-Remaining"] = str(remaining)
                return response
            return await call_next(request)

    app.add_middleware(_RateLimitMiddleware)

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(_request, exc: Exception):
        logger.exception("Unhandled server exception: %s", type(exc).__name__)
        return JSONResponse(
            {"detail": "Internal server error. Please try again later.", "code": "internal_server_error"},
            status_code=500,
        )

    @app.get("/", tags=["system"])
    def root():
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "mcp_endpoint": "/mcp",
            "mcp_tools": TOOL_NAMES,
            "docs": "/docs",
        }

    _health_cache: dict = {"ts": 0.0, "restaurants": 0, "dishes": 0}
    HEALTH_CACHE_TTL_SECONDS = 30.0

    @app.get("/health", tags=["system"])
    def health():
        import time as _time

        now = _time.monotonic()
        if now - _health_cache["ts"] < HEALTH_CACHE_TTL_SECONDS and _health_cache["ts"] > 0:
            rest_count = _health_cache["restaurants"]
            dish_count = _health_cache["dishes"]
        else:
            with SessionLocal() as db:
                # Single round-trip scalar subquery count (reduces cross-region DB RTT)
                r_sub = select(func.count(Restaurant.id)).scalar_subquery()
                d_sub = select(func.count(Dish.id)).scalar_subquery()
                row = db.execute(select(r_sub, d_sub)).one()
                rest_count, dish_count = int(row[0] or 0), int(row[1] or 0)
            _health_cache["ts"] = now
            _health_cache["restaurants"] = rest_count
            _health_cache["dishes"] = dish_count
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
    app.include_router(tracking_router.router)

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
