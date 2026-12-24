"""Safe local live Gemini integration test (never prints or logs GEMINI_API_KEY)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def main() -> None:
    get_settings.cache_clear()
    settings = get_settings()

    if not settings.gemini_api_key:
        print("NOT RUN: GEMINI_API_KEY is not set in local .env or environment.")
        print("Copy .env.example to .env, set LLM_PROVIDER=gemini and GEMINI_API_KEY=<your key>, then re-run.")
        sys.exit(2)

    active = settings.active_llm_provider()
    print(f"Active LLM provider: {active} (model: {settings.llm_model or 'gemini-2.0-flash'})")
    if active != "gemini":
        print(f"WARNING: Expected active provider 'gemini', got '{active}'. Check LLM_PROVIDER in .env.")

    with TestClient(app) as client:
        tok = client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 400},
        ).json()["token"]
        headers = {"Authorization": f"Bearer {tok}"}

        resp = client.post(
            "/api/agent/chat",
            headers=headers,
            json={"message": "Find me a spicy vegetarian dish under 350 in Bengaluru and show me a preview without placing the order."},
        )
        print(f"HTTP status: {resp.status_code}")
        data = resp.json()

        summary = {
            "provider": data.get("provider"),
            "tool_calls": [t["tool"] for t in data.get("tool_trace", [])],
            "tool_call_count": len(data.get("tool_trace", [])),
            "active_order_auto_placed": data.get("active_order") is not None,
            "requires_confirmation": data.get("requires_confirmation"),
            "latency_ms": data.get("latency_ms"),
            "estimated_cost_usd": data.get("estimated_cost_usd"),
            "reply_preview": (data.get("reply") or "")[:300],
        }
        print(json.dumps(summary, indent=2, ensure_ascii=False))

        used_gemini = str(data.get("provider", "")).startswith("gemini:")
        called_tools = len(data.get("tool_trace", [])) > 0
        no_auto_order = data.get("active_order") is None
        if used_gemini and called_tools and no_auto_order:
            print("\nPASS: Live Gemini tool calling succeeded without auto-placing an order.")
            sys.exit(0)
        print("\nFAIL: Check provider/logs above (if provider fell back to local_rule_engine, verify model name and quota).")
        sys.exit(1)


if __name__ == "__main__":
    main()
