"""Modular LLM provider abstraction with native tool calling (OpenAI, Anthropic, Gemini)."""

from __future__ import annotations

import json
import logging
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, List, Optional

import httpx

from app.config import get_settings
from app.observability.events import current_llm_override, emit_event

logger = logging.getLogger(__name__)


def _resolve_provider_and_model() -> tuple[str, str]:
    """Resolve effective (provider, model), honoring per-run ContextVar override when present."""
    settings = get_settings()
    override = current_llm_override.get()
    if override is not None:
        prov, mdl = override
        prov = (prov or "local").lower().strip()
        if prov == "gemini" and settings.gemini_api_key:
            return "gemini", (mdl or settings.llm_model or "gemini-flash-lite-latest").strip()
        if prov == "openai" and settings.openai_api_key:
            return "openai", (mdl or settings.llm_model or "gpt-4o-mini").strip()
        if prov == "anthropic" and settings.anthropic_api_key:
            return "anthropic", (mdl or settings.llm_model or "claude-3-5-sonnet-20241022").strip()
        if prov == "local":
            return "local", "local_rule_engine"
        # Requested external provider has no configured key
        return prov, (mdl or settings.llm_model or "").strip()
    prov = settings.active_llm_provider()
    return prov, (settings.llm_model or "").strip()

# Bounded retry configuration for transient Gemini errors (HTTP 429, 500 & 503 only)
GEMINI_MAX_RETRIES = 2
GEMINI_BASE_BACKOFF_SECONDS = 1.2
GEMINI_MAX_BACKOFF_SECONDS = 20.0
GEMINI_CONNECT_TIMEOUT_SECONDS = 10.0
GEMINI_READ_TIMEOUT_SECONDS = 18.0
GEMINI_TURN_DEADLINE_SECONDS = 40.0
GEMINI_RETRYABLE_STATUS_CODES = {429, 500, 503}
GEMINI_FAILOVER_STATUS_CODES = {404, 429, 500, 503}
GEMINI_FAILOVER_REASONS = {"timeout", "retry_after_exceeds_limit"}

# Mutating MCP tools that must never be blindly re-executed on fallback after a mid-turn LLM failure
MUTATING_TOOLS = {"add_to_cart", "place_order", "cancel_order"}
READ_ONLY_TOOLS = {"search_restaurants", "get_menu", "view_cart", "track_order"}
MAX_TOOL_CALLS_PER_TURN = 10


def _compact_tool_result_for_llm(tool_name: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """Return a concise, token-efficient projection of tool outputs for Gemini functionResponse.

    Full payloads remain preserved for UI cards, tool traces, and backend state.
    """
    if not isinstance(result, dict):
        return {"result": result}
    if not result.get("ok", True):
        return {
            "ok": False,
            "code": result.get("code"),
            "error": result.get("error"),
        }
    if tool_name == "search_restaurants":
        rests = result.get("restaurants") or []
        compact_rests = []
        for r in rests[:8]:
            entry: Dict[str, Any] = {
                "id": r.get("id"),
                "name": r.get("name"),
                "cuisine": r.get("cuisine"),
                "rating": r.get("rating"),
                "eta": r.get("estimated_eta_minutes"),
                "min_p": r.get("min_dish_price"),
                "min_total": r.get("min_dish_total"),
            }
            if r.get("has_prompt_injection_flag"):
                entry["flagged"] = True
            compact_rests.append(entry)
        return {
            "ok": True,
            "count": result.get("count", len(rests)),
            "restaurants": compact_rests,
        }
    if tool_name == "get_menu":
        rest = result.get("restaurant") or {}
        dishes = [d for d in (result.get("dishes") or []) if d.get("eligible_for_user", True)]
        compact_dishes = []
        for d in dishes[:12]:
            de: Dict[str, Any] = {
                "id": d.get("id"),
                "name": d.get("name"),
                "price": d.get("price"),
                "total": d.get("estimated_total"),
                "spice": d.get("spice_level"),
                "veg_type": d.get("veg_type"),
                "eta": d.get("estimated_eta_minutes"),
            }
            if d.get("jain_friendly"):
                de["jain_friendly"] = True
            if d.get("allergens"):
                de["alg"] = d["allergens"]
            compact_dishes.append(de)
        out: Dict[str, Any] = {
            "ok": True,
            "restaurant": {"id": rest.get("id"), "name": rest.get("name"), "rating": rest.get("rating"), "open": rest.get("is_open")},
            "eligible": result.get("eligible_count", len(dishes)),
            "dishes": compact_dishes,
        }
        if result.get("hint"):
            out["hint"] = result["hint"]
        if result.get("closest_safe_options"):
            out["closest_safe_options"] = result["closest_safe_options"]
        return out
    if tool_name == "track_order":
        return {
            "ok": True,
            "order_id": result.get("order_id"),
            "restaurant_name": result.get("restaurant_name"),
            "status": result.get("status"),
            "remaining_minutes": result.get("remaining_minutes"),
            "total": result.get("total"),
            "can_cancel": result.get("can_cancel"),
        }
    return result


class LLMProviderError(Exception):
    """Structured non-secret error raised when an external LLM provider fails."""

    def __init__(
        self,
        provider: str,
        reason: str,
        message: str,
        status_code: Optional[int] = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        estimated_cost_usd: float = 0.0,
    ):
        super().__init__(message)
        self.provider = provider
        self.reason = reason
        self.message = message
        self.status_code = status_code
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.estimated_cost_usd = estimated_cost_usd


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: Dict[str, Any]


@dataclass
class LLMResult:
    content: str
    provider: str
    model: str
    estimated_cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls_made: List[Dict[str, Any]] = field(default_factory=list)
    requested_provider: Optional[str] = None
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    error: bool = False
    retry_count: int = 0
    rounds_completed: int = 0


def _estimate_cost(provider: str, input_tokens: int, output_tokens: int) -> float:
    # Conservative approximate pricing per 1M tokens for small/default models
    rates = {
        "openai": (0.15, 0.60),       # gpt-4o-mini class
        "anthropic": (3.00, 15.00),   # claude-3-5-sonnet class
        "gemini": (0.10, 0.40),       # gemini-2.0-flash class
        "local": (0.0, 0.0),
    }
    in_r, out_r = rates.get(provider, (0.0, 0.0))
    return round((input_tokens * in_r + output_tokens * out_r) / 1_000_000, 6)


def _run_openai_loop(
    system_prompt: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    execute_tool: Callable[[str, Dict[str, Any]], Dict[str, Any]],
    max_rounds: int = 6,
) -> LLMResult:
    from openai import OpenAI

    settings = get_settings()
    model = settings.llm_model or "gpt-4o-mini"
    client = OpenAI(api_key=settings.openai_api_key)

    conv: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}, *messages]
    total_in = 0
    total_out = 0
    calls_made: List[Dict[str, Any]] = []

    for _ in range(max_rounds):
        resp = client.chat.completions.create(
            model=model,
            messages=conv,
            tools=tools,
            tool_choice="auto",
            temperature=0.2,
        )
        if resp.usage:
            total_in += resp.usage.prompt_tokens or 0
            total_out += resp.usage.completion_tokens or 0

        msg = resp.choices[0].message
        if not msg.tool_calls:
            return LLMResult(
                content=msg.content or "",
                provider="openai",
                model=model,
                estimated_cost_usd=_estimate_cost("openai", total_in, total_out),
                input_tokens=total_in,
                output_tokens=total_out,
                tool_calls_made=calls_made,
            )

        conv.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in msg.tool_calls
                ],
            }
        )
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            res = execute_tool(tc.function.name, args)
            calls_made.append({"name": tc.function.name, "arguments": args, "result": res})
            conv.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(res, ensure_ascii=False),
                }
            )

    return LLMResult(
        content="I gathered the menu and cart details for you. Please review and let me know how you'd like to proceed.",
        provider="openai",
        model=model,
        estimated_cost_usd=_estimate_cost("openai", total_in, total_out),
        input_tokens=total_in,
        output_tokens=total_out,
        tool_calls_made=calls_made,
    )


def _run_anthropic_loop(
    system_prompt: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    execute_tool: Callable[[str, Dict[str, Any]], Dict[str, Any]],
    max_rounds: int = 6,
) -> LLMResult:
    settings = get_settings()
    model = settings.llm_model or "claude-3-5-sonnet-20241022"

    anth_tools = [
        {
            "name": t["function"]["name"],
            "description": t["function"]["description"],
            "input_schema": t["function"]["parameters"],
        }
        for t in tools
    ]
    conv = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] in {"user", "assistant"}]
    total_in = 0
    total_out = 0
    calls_made: List[Dict[str, Any]] = []

    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }

    with httpx.Client(timeout=45.0) as client:
        for _ in range(max_rounds):
            resp = client.post(
                "https://api.anthropic.com/v1/messages",
                headers=headers,
                json={
                    "model": model,
                    "max_tokens": 1024,
                    "system": system_prompt,
                    "messages": conv,
                    "tools": anth_tools,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage", {})
            total_in += usage.get("input_tokens", 0)
            total_out += usage.get("output_tokens", 0)

            blocks = data.get("content", [])
            tool_uses = [b for b in blocks if b.get("type") == "tool_use"]
            text_parts = [b.get("text", "") for b in blocks if b.get("type") == "text"]

            if not tool_uses:
                return LLMResult(
                    content="\n".join(text_parts).strip(),
                    provider="anthropic",
                    model=model,
                    estimated_cost_usd=_estimate_cost("anthropic", total_in, total_out),
                    input_tokens=total_in,
                    output_tokens=total_out,
                    tool_calls_made=calls_made,
                )

            conv.append({"role": "assistant", "content": blocks})
            tool_results = []
            for tu in tool_uses:
                args = tu.get("input") or {}
                res = execute_tool(tu["name"], args)
                calls_made.append({"name": tu["name"], "arguments": args, "result": res})
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tu["id"],
                        "content": json.dumps(res, ensure_ascii=False),
                    }
                )
            conv.append({"role": "user", "content": tool_results})

    return LLMResult(
        content="I reviewed the options and your cart. Please confirm how you would like to proceed.",
        provider="anthropic",
        model=model,
        estimated_cost_usd=_estimate_cost("anthropic", total_in, total_out),
        input_tokens=total_in,
        output_tokens=total_out,
        tool_calls_made=calls_made,
    )


def _sanitize_gemini_schema(schema: Any) -> Any:
    """Strip JSON Schema keywords rejected by Gemini's functionDeclarations proto (e.g., default)."""
    if isinstance(schema, dict):
        return {
            k: _sanitize_gemini_schema(v)
            for k, v in schema.items()
            if k not in {"default", "$schema", "additionalProperties"}
        }
    if isinstance(schema, list):
        return [_sanitize_gemini_schema(item) for item in schema]
    return schema


def _parse_retry_after_raw(header_value: Optional[str]) -> Optional[float]:
    """Parse HTTP Retry-After header (delta-seconds or HTTP-date) without capping."""
    if not header_value:
        return None
    raw = header_value.strip()
    if not raw:
        return None
    try:
        secs = float(raw)
        return max(0.0, secs)
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, delta)
    except Exception:
        return None


def _parse_retry_after(header_value: Optional[str]) -> Optional[float]:
    """Parse HTTP Retry-After header (delta-seconds or HTTP-date), capped at GEMINI_MAX_BACKOFF_SECONDS."""
    raw = _parse_retry_after_raw(header_value)
    if raw is None:
        return None
    return min(GEMINI_MAX_BACKOFF_SECONDS, raw)


def _compute_gemini_backoff(attempt: int, retry_after_header: Optional[str] = None) -> float:
    """Bounded exponential backoff with jitter, honoring Retry-After when valid."""
    ra = _parse_retry_after(retry_after_header)
    if ra is not None:
        return ra
    exp = min(GEMINI_MAX_BACKOFF_SECONDS, GEMINI_BASE_BACKOFF_SECONDS * (2 ** attempt))
    jitter = random.uniform(0.75, 1.25)
    return min(GEMINI_MAX_BACKOFF_SECONDS, round(exp * jitter, 3))


def _extract_gemini_error_info(resp: httpx.Response, secret_key: str = "") -> tuple[Optional[str], Optional[str]]:
    """Extract safe (error.status, truncated error.message) without ever leaking API keys."""
    err_status: Optional[str] = None
    err_msg: Optional[str] = None
    try:
        err_obj = (resp.json() or {}).get("error") or {}
        if isinstance(err_obj, dict):
            raw_st = err_obj.get("status")
            raw_msg = err_obj.get("message")
            if isinstance(raw_st, str) and raw_st.strip():
                err_status = raw_st.strip()[:64]
            if isinstance(raw_msg, str) and raw_msg.strip():
                cleaned = raw_msg.strip().replace("\r", " ").replace("\n", " ")
                if secret_key and len(secret_key) >= 8:
                    cleaned = cleaned.replace(secret_key, "[REDACTED]")
                # Scrub Gemini-style API key tokens (AIza... and AQ.-prefixed) if echoed by upstream
                import re as _re
                cleaned = _re.sub(r"AIza[0-9A-Za-z_\-]{12,}", "[REDACTED]", cleaned)
                cleaned = _re.sub(r"AQ\.[A-Za-z0-9._-]+", "[REDACTED]", cleaned)
                err_msg = cleaned[:240]
    except Exception:
        pass
    return err_status, err_msg


def _build_gemini_generation_config(model: str, include_thinking: bool = True) -> Dict[str, Any]:
    """Low-latency generationConfig with minimal/zero thinking where supported."""
    cfg: Dict[str, Any] = {
        "temperature": 0.2,
        "maxOutputTokens": 1024,
    }
    if include_thinking:
        low = (model or "").lower()
        if "2.5-flash" in low:
            cfg["thinkingConfig"] = {"thinkingBudget": 0}
        elif any(tag in low for tag in ("hydrogen", "pro", "thinking", "3.", "4-")) and "flash-lite" not in low:
            cfg["thinkingConfig"] = {"thinkingBudget": 128}
    return cfg


def _gemini_post_with_retry(
    client: httpx.Client,
    url: str,
    headers: Dict[str, str],
    payload: Dict[str, Any],
    max_retries: int = GEMINI_MAX_RETRIES,
    model_name: str = "",
    deadline_monotonic: Optional[float] = None,
    retry_counter: Optional[List[int]] = None,
) -> httpx.Response:
    """POST to Gemini generateContent with bounded backoff & jitter on 429/503 only.

    Only wraps the outbound HTTP request; tool calls are NEVER retried here.
    Never logs or includes API keys in error messages.
    """
    last_error: Optional[LLMProviderError] = None
    for attempt in range(max_retries + 1):
        if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
            raise LLMProviderError(
                provider="gemini",
                reason="deadline_exceeded",
                message="Gemini turn deadline exceeded before retry completed.",
            )
        t0 = time.perf_counter()
        emit_event(
            "llm_request_started",
            {"provider": "gemini", "model": model_name, "attempt": attempt + 1, "max_attempts": max_retries + 1},
            severity="info",
        )
        try:
            call_kwargs: Dict[str, Any] = {"headers": headers, "json": payload}
            if deadline_monotonic is not None:
                remaining = deadline_monotonic - time.monotonic()
                per_call_read = max(2.0, min(GEMINI_READ_TIMEOUT_SECONDS, remaining))
                call_kwargs["timeout"] = httpx.Timeout(
                    connect=min(GEMINI_CONNECT_TIMEOUT_SECONDS, per_call_read),
                    read=per_call_read,
                    write=15.0,
                    pool=10.0,
                )
            resp = client.post(url, **call_kwargs)
        except httpx.TimeoutException as exc:
            dt = round((time.perf_counter() - t0) * 1000, 1)
            emit_event(
                "llm_timeout",
                {"provider": "gemini", "model": model_name, "attempt": attempt + 1, "latency_ms": dt, "error": type(exc).__name__},
                severity="error",
            )
            raise LLMProviderError(
                provider="gemini",
                reason="timeout",
                message=f"Gemini API request timed out ({type(exc).__name__}).",
            ) from exc
        except httpx.RequestError as exc:
            dt = round((time.perf_counter() - t0) * 1000, 1)
            emit_event(
                "llm_error",
                {"provider": "gemini", "model": model_name, "attempt": attempt + 1, "latency_ms": dt, "reason": "network_error"},
                severity="error",
            )
            raise LLMProviderError(
                provider="gemini",
                reason="network_error",
                message=f"Gemini API network error ({type(exc).__name__}).",
            ) from exc

        dt = round((time.perf_counter() - t0) * 1000, 1)
        secret_key = headers.get("x-goog-api-key", "")
        if resp.status_code not in GEMINI_RETRYABLE_STATUS_CODES:
            if resp.status_code >= 400:
                err_status, err_msg = _extract_gemini_error_info(resp, secret_key=secret_key)
                event_payload: Dict[str, Any] = {
                    "provider": "gemini",
                    "model": model_name,
                    "status_code": resp.status_code,
                    "latency_ms": dt,
                    "attempt": attempt + 1,
                }
                if err_status:
                    event_payload["error_status"] = err_status
                if err_msg:
                    event_payload["error_message"] = err_msg
                emit_event("llm_http_response", event_payload, severity="error")
                detail_bits = [b for b in (err_status, err_msg) if b]
                detail_suffix = f" ({': '.join(detail_bits)})" if detail_bits else ""
                raise LLMProviderError(
                    provider="gemini",
                    reason=f"http_{resp.status_code}",
                    status_code=resp.status_code,
                    message=f"Gemini API returned non-retryable HTTP {resp.status_code}{detail_suffix}.",
                )
            in_tok = None
            out_tok = None
            try:
                um = resp.json().get("usageMetadata") or {}
                in_tok = um.get("promptTokenCount")
                out_tok = um.get("candidatesTokenCount")
            except Exception:
                pass
            emit_event(
                "llm_http_response",
                {
                    "provider": "gemini",
                    "model": model_name,
                    "status_code": resp.status_code,
                    "latency_ms": dt,
                    "attempt": attempt + 1,
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                },
                severity="success",
            )
            return resp

        retry_after = resp.headers.get("retry-after") or resp.headers.get("Retry-After")
        err_status, err_msg = _extract_gemini_error_info(resp, secret_key=secret_key)
        warn_payload: Dict[str, Any] = {
            "provider": "gemini",
            "model": model_name,
            "status_code": resp.status_code,
            "latency_ms": dt,
            "attempt": attempt + 1,
            "retry_after": retry_after,
        }
        if err_status:
            warn_payload["error_status"] = err_status
        if err_msg:
            warn_payload["error_message"] = err_msg
        emit_event("llm_http_response", warn_payload, severity="warning")
        detail_bits = [b for b in (err_status, err_msg) if b]
        detail_suffix = f" ({': '.join(detail_bits)})" if detail_bits else ""
        last_error = LLMProviderError(
            provider="gemini",
            reason=f"http_{resp.status_code}",
            status_code=resp.status_code,
            message=f"Gemini API returned HTTP {resp.status_code} after {attempt + 1} attempt(s){detail_suffix}.",
        )
        if attempt >= max_retries:
            break

        raw_ra = _parse_retry_after_raw(retry_after)
        if raw_ra is not None and raw_ra > GEMINI_MAX_BACKOFF_SECONDS:
            last_error = LLMProviderError(
                provider="gemini",
                reason="retry_after_exceeds_limit",
                status_code=resp.status_code,
                message=(
                    f"Gemini HTTP {resp.status_code} requested Retry-After={raw_ra:.0f}s "
                    f"(exceeds {GEMINI_MAX_BACKOFF_SECONDS:.0f}s interactive limit); failing fast to safe fallback."
                ),
            )
            break

        wait_s = _compute_gemini_backoff(attempt, retry_after)
        if deadline_monotonic is not None and (time.monotonic() + wait_s) >= deadline_monotonic:
            last_error = LLMProviderError(
                provider="gemini",
                reason="deadline_exceeded",
                status_code=resp.status_code,
                message=f"Gemini HTTP {resp.status_code}; skipping retry because turn deadline would be exceeded.",
            )
            break
        if retry_counter is not None:
            retry_counter[0] += 1
        emit_event(
            "llm_retry",
            {
                "provider": "gemini",
                "model": model_name,
                "status_code": resp.status_code,
                "attempt": attempt + 1,
                "backoff_seconds": wait_s,
                "retry_after": retry_after,
            },
            severity="warning",
        )
        logger.warning(
            "gemini_retry model=%s status=%d attempt=%d/%d backoff_s=%.2f retry_after=%s",
            model_name,
            resp.status_code,
            attempt + 1,
            max_retries + 1,
            wait_s,
            retry_after or "none",
        )
        time.sleep(wait_s)

    assert last_error is not None
    raise last_error


def _run_gemini_loop(
    system_prompt: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    execute_tool: Callable[[str, Dict[str, Any]], Dict[str, Any]],
    max_rounds: int = 4,
) -> LLMResult:
    settings = get_settings()
    _, override_model = _resolve_provider_and_model()
    primary_model = (override_model or settings.llm_model or "gemini-flash-lite-latest").strip()
    candidate_models = [primary_model] + [
        m for m in settings.llm_fallback_model_list if m != primary_model
    ]

    func_decls = []
    for t in tools:
        fn = t["function"]
        decl: Dict[str, Any] = {
            "name": fn["name"],
            "description": fn["description"],
        }
        params = _sanitize_gemini_schema(fn.get("parameters") or {})
        if params.get("properties"):
            decl["parameters"] = params
        func_decls.append(decl)

    base_contents: List[Dict[str, Any]] = [
        {
            "role": "user" if m["role"] == "user" else "model",
            "parts": [{"text": m["content"]}],
        }
        for m in messages
        if m["role"] in {"user", "assistant"}
    ]
    total_in = 0
    total_out = 0
    retry_counter = [0]
    deadline = time.monotonic() + GEMINI_TURN_DEADLINE_SECONDS
    headers = {
        "x-goog-api-key": settings.gemini_api_key.strip(),
        "Content-Type": "application/json",
    }
    timeout = httpx.Timeout(
        connect=GEMINI_CONNECT_TIMEOUT_SECONDS,
        read=GEMINI_READ_TIMEOUT_SECONDS,
        write=15.0,
        pool=10.0,
    )

    last_exc: Optional[LLMProviderError] = None
    mutating_executed_any = False

    with httpx.Client(timeout=timeout) as client:
        for model_idx, model in enumerate(candidate_models):
            contents: List[Dict[str, Any]] = list(base_contents)
            calls_made: List[Dict[str, Any]] = []
            read_cache: Dict[str, Dict[str, Any]] = {}
            total_tool_calls = 0
            rounds_completed = 0
            include_thinking = True
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

            try:
                for _ in range(max_rounds):
                    payload: Dict[str, Any] = {
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": contents,
                        "tools": [{"functionDeclarations": func_decls}],
                        "generationConfig": _build_gemini_generation_config(model, include_thinking=include_thinking),
                    }
                    try:
                        resp = _gemini_post_with_retry(
                            client=client,
                            url=url,
                            headers=headers,
                            payload=payload,
                            model_name=model,
                            deadline_monotonic=deadline,
                            retry_counter=retry_counter,
                        )
                    except LLMProviderError as exc:
                        # Cleanly drop thinkingConfig if this model rejects it (HTTP 400)
                        if (
                            include_thinking
                            and "thinkingConfig" in payload.get("generationConfig", {})
                            and exc.status_code == 400
                            and any(
                                k in exc.message.lower()
                                for k in ("thinking", "thinkingconfig", "thinkingbudget", "invalid argument", "invalid_argument")
                            )
                        ):
                            include_thinking = False
                            payload["generationConfig"] = _build_gemini_generation_config(model, include_thinking=False)
                            resp = _gemini_post_with_retry(
                                client=client,
                                url=url,
                                headers=headers,
                                payload=payload,
                                model_name=model,
                                deadline_monotonic=deadline,
                                retry_counter=retry_counter,
                            )
                        else:
                            raise
                    rounds_completed += 1
                    data = resp.json()
                    meta = data.get("usageMetadata", {})
                    total_in += meta.get("promptTokenCount", 0)
                    total_out += meta.get("candidatesTokenCount", 0)

                    candidates = data.get("candidates") or []
                    if not candidates:
                        raise LLMProviderError(
                            provider="gemini",
                            reason="empty_response",
                            message="Gemini API returned no candidates.",
                            input_tokens=total_in,
                            output_tokens=total_out,
                            estimated_cost_usd=_estimate_cost("gemini", total_in, total_out) if (total_in or total_out) else 0.0,
                        )
                    content = candidates[0].get("content", {})
                    parts = content.get("parts", [])
                    fcalls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
                    texts = [p.get("text", "") for p in parts if isinstance(p, dict) and "text" in p]

                    if not fcalls:
                        final_text = "\n".join(texts).strip()
                        if not final_text:
                            raise LLMProviderError(
                                provider="gemini",
                                reason="empty_response",
                                message="Gemini API returned an empty text response with no tool calls.",
                                input_tokens=total_in,
                                output_tokens=total_out,
                                estimated_cost_usd=_estimate_cost("gemini", total_in, total_out) if (total_in or total_out) else 0.0,
                            )
                        return LLMResult(
                            content=final_text,
                            provider="gemini",
                            model=model,
                            estimated_cost_usd=_estimate_cost("gemini", total_in, total_out),
                            input_tokens=total_in,
                            output_tokens=total_out,
                            tool_calls_made=calls_made,
                            requested_provider="gemini",
                            retry_count=retry_counter[0],
                            rounds_completed=rounds_completed,
                        )

                    contents.append({"role": "model", "parts": parts})
                    resp_parts = []
                    seen_mutating_round: set[str] = set()
                    for fc in fcalls:
                        fc_name = str(fc.get("name") or "")
                        raw_args = fc.get("args")
                        args = raw_args if isinstance(raw_args, dict) else {}
                        sig = f"{fc_name}:{json.dumps(args, sort_keys=True, default=str)}"
                        if fc_name in MUTATING_TOOLS and sig in seen_mutating_round:
                            res = {
                                "ok": False,
                                "code": "duplicate_tool_call_blocked",
                                "error": f"Duplicate '{fc_name}' call in the same round was skipped to prevent double execution.",
                            }
                        elif total_tool_calls >= MAX_TOOL_CALLS_PER_TURN:
                            res = {
                                "ok": False,
                                "code": "tool_call_budget_exceeded",
                                "error": "Maximum tool calls for this turn reached; summarize available results for the user.",
                            }
                        elif fc_name in READ_ONLY_TOOLS and sig in read_cache:
                            # Reuse identical read-only tool result within the same turn to save DB/MCP RTT
                            res = read_cache[sig]
                        else:
                            if fc_name in MUTATING_TOOLS:
                                seen_mutating_round.add(sig)
                            total_tool_calls += 1
                            res = execute_tool(fc_name, args)
                            if fc_name in READ_ONLY_TOOLS and res.get("ok", False):
                                read_cache[sig] = res
                            elif fc_name in MUTATING_TOOLS and res.get("ok", False):
                                # Invalidate read cache and disallow model failover after mutation
                                mutating_executed_any = True
                                read_cache.clear()
                        calls_made.append({"name": fc_name, "arguments": args, "result": res})
                        resp_parts.append(
                            {
                                "functionResponse": {
                                    "name": fc_name,
                                    "response": {"result": _compact_tool_result_for_llm(fc_name, res)},
                                }
                            }
                        )
                    contents.append({"role": "user", "parts": resp_parts})

                # All max_rounds ended with tool calls — always run one tool-free synthesis call
                # so Gemini writes a grounded summary (or honestly reports no match + closest safe options)
                # instead of exposing a hardcoded fallback line.
                final_content = "I checked the menus and prepared your options. Let me know how you'd like to proceed."
                if calls_made:
                    try:
                        synth_contents = list(contents) + [
                            {
                                "role": "user",
                                "parts": [
                                    {
                                        "text": (
                                            "Using ONLY the tool results above, write a concise, friendly answer now. "
                                            "List matching safe restaurants/dishes with prices and ETAs, or honestly state "
                                            "if no dishes matched under the requested price/cuisine filter and suggest the "
                                            "closest safe options returned above. Do not invent items or call tools."
                                        )
                                    }
                                ],
                            }
                        ]
                        synth_payload: Dict[str, Any] = {
                            "systemInstruction": {"parts": [{"text": system_prompt}]},
                            "contents": synth_contents,
                            "generationConfig": _build_gemini_generation_config(model, include_thinking=include_thinking),
                        }
                        synth_deadline = max(deadline, time.monotonic() + 8.0)
                        synth_resp = _gemini_post_with_retry(
                            client=client,
                            url=url,
                            headers=headers,
                            payload=synth_payload,
                            max_retries=0,
                            model_name=model,
                            deadline_monotonic=synth_deadline,
                            retry_counter=retry_counter,
                        )
                        rounds_completed += 1
                        synth_data = synth_resp.json()
                        synth_meta = synth_data.get("usageMetadata", {})
                        total_in += synth_meta.get("promptTokenCount", 0)
                        total_out += synth_meta.get("candidatesTokenCount", 0)
                        synth_cands = synth_data.get("candidates") or []
                        if synth_cands:
                            synth_parts = synth_cands[0].get("content", {}).get("parts", [])
                            synth_texts = [p.get("text", "") for p in synth_parts if isinstance(p, dict) and p.get("text")]
                            joined = "\n".join(synth_texts).strip()
                            if joined:
                                final_content = joined
                    except LLMProviderError as synth_exc:
                        logger.warning(
                            "gemini_final_synthesis_skipped model=%s reason=%s",
                            model,
                            synth_exc.reason,
                        )

                return LLMResult(
                    content=final_content,
                    provider="gemini",
                    model=model,
                    estimated_cost_usd=_estimate_cost("gemini", total_in, total_out),
                    input_tokens=total_in,
                    output_tokens=total_out,
                    tool_calls_made=calls_made,
                    requested_provider="gemini",
                    retry_count=retry_counter[0],
                    rounds_completed=rounds_completed,
                )
            except LLMProviderError as exc:
                # Preserve partial token/cost accounting from earlier successful rounds
                exc.input_tokens = total_in
                exc.output_tokens = total_out
                exc.estimated_cost_usd = _estimate_cost("gemini", total_in, total_out) if (total_in or total_out) else 0.0
                last_exc = exc

                can_failover = (
                    not mutating_executed_any
                    and model_idx + 1 < len(candidate_models)
                    and time.monotonic() < deadline
                    and (
                        exc.status_code in GEMINI_FAILOVER_STATUS_CODES
                        or exc.reason in GEMINI_FAILOVER_REASONS
                    )
                )
                if not can_failover:
                    raise exc
                next_model = candidate_models[model_idx + 1]
                emit_event(
                    "llm_model_failover",
                    {
                        "provider": "gemini",
                        "from_model": model,
                        "to_model": next_model,
                        "reason": exc.reason,
                        "status_code": exc.status_code,
                    },
                    severity="warning",
                )
                logger.warning(
                    "gemini_failover from_model=%s to_model=%s reason=%s status=%s",
                    model,
                    next_model,
                    exc.reason,
                    exc.status_code,
                )

    assert last_exc is not None
    raise last_exc


def call_configured_llm(
    system_prompt: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    execute_tool: Callable[[str, Dict[str, Any]], Dict[str, Any]],
) -> Optional[LLMResult]:
    """Run the configured external LLM provider if API key is present; else return None.

    If a mutating tool (add_to_cart, place_order, cancel_order) already executed during
    the turn and a subsequent LLM round fails, do NOT return None (which would trigger
    a duplicate local-agent fallback execution). Return an explicit error LLMResult instead.
    """
    provider, model_override = _resolve_provider_and_model()
    if provider == "local":
        return None
    settings = get_settings()
    if provider == "openai" and not settings.openai_api_key:
        raise LLMProviderError(provider="openai", reason="missing_api_key", message="OPENAI_API_KEY is not configured.")
    if provider == "anthropic" and not settings.anthropic_api_key:
        raise LLMProviderError(provider="anthropic", reason="missing_api_key", message="ANTHROPIC_API_KEY is not configured.")
    if provider == "gemini" and not settings.gemini_api_key:
        raise LLMProviderError(provider="gemini", reason="missing_api_key", message="GEMINI_API_KEY is not configured.")

    mutating_executed: List[str] = []

    def _tracked_execute(tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        res = execute_tool(tool_name, args)
        if tool_name in MUTATING_TOOLS and res.get("ok", False):
            mutating_executed.append(tool_name)
        return res

    try:
        if provider == "openai":
            t_oa = time.perf_counter()
            emit_event("llm_request_started", {"provider": "openai", "model": model_override or "gpt-4o-mini"}, severity="info")
            res = _run_openai_loop(system_prompt, messages, tools, _tracked_execute)
            emit_event(
                "llm_http_response",
                {
                    "provider": "openai",
                    "model": res.model,
                    "status_code": 200,
                    "latency_ms": round((time.perf_counter() - t_oa) * 1000, 1),
                    "input_tokens": res.input_tokens,
                    "output_tokens": res.output_tokens,
                },
                severity="success",
            )
        elif provider == "anthropic":
            t_an = time.perf_counter()
            emit_event("llm_request_started", {"provider": "anthropic", "model": model_override or "claude-3-5-sonnet-20241022"}, severity="info")
            res = _run_anthropic_loop(system_prompt, messages, tools, _tracked_execute)
            emit_event(
                "llm_http_response",
                {
                    "provider": "anthropic",
                    "model": res.model,
                    "status_code": 200,
                    "latency_ms": round((time.perf_counter() - t_an) * 1000, 1),
                    "input_tokens": res.input_tokens,
                    "output_tokens": res.output_tokens,
                },
                severity="success",
            )
        elif provider == "gemini":
            res = _run_gemini_loop(system_prompt, messages, tools, _tracked_execute)
        else:
            return None
        res.requested_provider = provider
        return res
    except LLMProviderError as exc:
        logger.warning(
            "External LLM provider '%s' failed (%s: %s).",
            provider,
            exc.reason,
            exc.message,
        )
        if mutating_executed:
            actions = ", ".join(mutating_executed)
            return LLMResult(
                content=(
                    f"Your request ran `{actions}` successfully, but the AI response was interrupted "
                    f"({exc.message}). I did not retry those actions to avoid duplicate cart/order changes — "
                    "please check your cart or orders before continuing."
                ),
                provider=f"{provider}_error",
                model=model_override or get_settings().llm_model or "",
                estimated_cost_usd=exc.estimated_cost_usd,
                input_tokens=exc.input_tokens,
                output_tokens=exc.output_tokens,
                requested_provider=provider,
                fallback_used=False,
                fallback_reason=exc.reason,
                error=True,
            )
        raise exc
    except Exception as exc:
        reason = type(exc).__name__
        logger.warning("External LLM provider '%s' failed (%s); checking fallback safety.", provider, reason)
        if mutating_executed:
            actions = ", ".join(mutating_executed)
            return LLMResult(
                content=(
                    f"Your request ran `{actions}` successfully, but the AI response was interrupted "
                    f"({reason}). I did not retry those actions to avoid duplicate cart/order changes — "
                    "please check your cart or orders before continuing."
                ),
                provider=f"{provider}_error",
                model=get_settings().llm_model or "",
                requested_provider=provider,
                fallback_used=False,
                fallback_reason=reason,
                error=True,
            )
        raise LLMProviderError(provider=provider, reason=reason, message=f"External LLM provider '{provider}' failed ({reason}).") from exc
