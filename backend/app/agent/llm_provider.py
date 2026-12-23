"""Modular LLM provider abstraction with native tool calling (OpenAI, Anthropic, Gemini)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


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


def _run_gemini_loop(
    system_prompt: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    execute_tool: Callable[[str, Dict[str, Any]], Dict[str, Any]],
    max_rounds: int = 6,
) -> LLMResult:
    settings = get_settings()
    model = settings.llm_model or "gemini-2.0-flash"

    func_decls = [
        {
            "name": t["function"]["name"],
            "description": t["function"]["description"],
            "parameters": t["function"]["parameters"],
        }
        for t in tools
    ]
    contents: List[Dict[str, Any]] = [
        {
            "role": "user" if m["role"] == "user" else "model",
            "parts": [{"text": m["content"]}],
        }
        for m in messages
        if m["role"] in {"user", "assistant"}
    ]
    total_in = 0
    total_out = 0
    calls_made: List[Dict[str, Any]] = []
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    with httpx.Client(timeout=45.0) as client:
        for _ in range(max_rounds):
            resp = client.post(
                url,
                params={"key": settings.gemini_api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": contents,
                    "tools": [{"functionDeclarations": func_decls}],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            meta = data.get("usageMetadata", {})
            total_in += meta.get("promptTokenCount", 0)
            total_out += meta.get("candidatesTokenCount", 0)

            candidates = data.get("candidates") or []
            if not candidates:
                break
            content = candidates[0].get("content", {})
            parts = content.get("parts", [])
            fcalls = [p["functionCall"] for p in parts if "functionCall" in p]
            texts = [p.get("text", "") for p in parts if "text" in p]

            if not fcalls:
                return LLMResult(
                    content="\n".join(texts).strip(),
                    provider="gemini",
                    model=model,
                    estimated_cost_usd=_estimate_cost("gemini", total_in, total_out),
                    input_tokens=total_in,
                    output_tokens=total_out,
                    tool_calls_made=calls_made,
                )

            contents.append({"role": "model", "parts": parts})
            resp_parts = []
            for fc in fcalls:
                args = fc.get("args") or {}
                res = execute_tool(fc["name"], args)
                calls_made.append({"name": fc["name"], "arguments": args, "result": res})
                resp_parts.append(
                    {
                        "functionResponse": {
                            "name": fc["name"],
                            "response": {"result": res},
                        }
                    }
                )
            contents.append({"role": "user", "parts": resp_parts})

    return LLMResult(
        content="I checked the menus and prepared your options. Let me know how you'd like to proceed.",
        provider="gemini",
        model=model,
        estimated_cost_usd=_estimate_cost("gemini", total_in, total_out),
        input_tokens=total_in,
        output_tokens=total_out,
        tool_calls_made=calls_made,
    )


def call_configured_llm(
    system_prompt: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    execute_tool: Callable[[str, Dict[str, Any]], Dict[str, Any]],
) -> Optional[LLMResult]:
    """Run the configured external LLM provider if API key is present; else return None."""
    provider = get_settings().active_llm_provider()
    if provider == "local":
        return None
    try:
        if provider == "openai":
            return _run_openai_loop(system_prompt, messages, tools, execute_tool)
        if provider == "anthropic":
            return _run_anthropic_loop(system_prompt, messages, tools, execute_tool)
        if provider == "gemini":
            return _run_gemini_loop(system_prompt, messages, tools, execute_tool)
    except Exception as exc:
        logger.warning("External LLM provider '%s' failed (%s); falling back to local orchestrator.", provider, exc)
    return None
