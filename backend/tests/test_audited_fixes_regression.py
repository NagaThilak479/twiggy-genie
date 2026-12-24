"""Regression tests for audited fixes:
1. Fallback discovery safety ("Get me a light Jain lunch", "Find vegetarian restaurants in Chennai").
2. Explicit add-to-cart and confirmation-gated ordering.
3. Unified, deduplicated safety telemetry across REST, MCP, and Genie.
4. Dashboard pure helper accuracy (timeout overriding HTTP status, partial/unknown cost never $0.000000).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.agent.genie import _is_cart_mutation_intent
from app.database import SessionLocal
from app.mcp.server import execute_mcp_tool
from app.models.entities import Dish, Restaurant
from app.observability.events import current_owner_user_id, current_request_id

FORBIDDEN_ON_DISCOVERY = {"add_to_cart", "preview_order", "place_order", "cancel_order"}


def _get_live_events(client, headers) -> list[dict]:
    resp = client.get("/api/monitoring/live/events?after_id=0", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_get_me_a_light_jain_lunch_does_not_mutate_cart(client, make_eval_headers):
    assert _is_cart_mutation_intent("Get me a light Jain lunch") is False

    h, _ = make_eval_headers(diet="jain", city="Mumbai", budget=600)
    resp = client.post("/api/agent/chat", headers=h, json={"message": "Get me a light Jain lunch"})
    assert resp.status_code == 200
    data = resp.json()
    tools = {t["tool"] for t in data["tool_trace"]}

    assert "search_restaurants" in tools
    assert tools.isdisjoint(FORBIDDEN_ON_DISCOVERY)
    assert data["cart"]["item_count"] == 0
    assert data["order_preview"] is None
    assert data["active_order"] is None
    assert data["requires_confirmation"] is False

    events = _get_live_events(client, h)
    assert [e for e in events if e["event_type"] == "cart_mutation"] == []
    assert [e for e in events if e["event_type"] == "order_preview"] == []
    assert [e for e in events if e["event_type"] == "order_placed"] == []


def test_find_vegetarian_restaurants_in_chennai_remains_read_only(client, make_eval_headers):
    assert _is_cart_mutation_intent("Find vegetarian restaurants in Chennai") is False

    h, _ = make_eval_headers(diet="veg", city="Chennai", budget=500)
    resp = client.post(
        "/api/agent/chat",
        headers=h,
        json={"message": "Find vegetarian restaurants in Chennai"},
    )
    assert resp.status_code == 200
    data = resp.json()
    tools = {t["tool"] for t in data["tool_trace"]}

    assert "search_restaurants" in tools
    assert tools.isdisjoint(FORBIDDEN_ON_DISCOVERY)
    assert data["cart"]["item_count"] == 0
    assert data["active_order"] is None
    assert data["requires_confirmation"] is False

    events = _get_live_events(client, h)
    assert [e for e in events if e["event_type"] == "cart_mutation"] == []


def test_add_specific_dish_to_cart_and_no_order_without_confirmation(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)

    # Pick a real open veg dish from the DB
    with SessionLocal() as db:
        dish = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
            .first()
        )
        assert dish is not None
        dish_id = dish.id

    resp = client.post(
        "/api/agent/chat",
        headers=h,
        json={"message": f"Add {dish_id} to my cart"},
    )
    assert resp.status_code == 200
    data = resp.json()
    tools = [t["tool"] for t in data["tool_trace"]]

    assert "add_to_cart" in tools
    assert "place_order" not in tools
    assert data["cart"]["item_count"] == 1
    assert data["cart"]["items"][0]["dish_id"] == dish_id
    assert data["active_order"] is None
    assert data["requires_confirmation"] is True
    assert len(client.get("/api/orders", headers=h).json()) == 0

    # Genie turn emitted exactly ONE cart_mutation and ONE order_preview (no duplicates)
    events = _get_live_events(client, h)
    cart_muts = [e for e in events if e["event_type"] == "cart_mutation"]
    previews = [e for e in events if e["event_type"] == "order_preview"]
    placed = [e for e in events if e["event_type"] == "order_placed"]

    assert len(cart_muts) == 1
    assert cart_muts[0]["payload"]["action"] == "add"
    assert cart_muts[0]["payload"]["dish_id"] == dish_id
    assert cart_muts[0]["payload"]["ok"] is True
    assert len(previews) == 1
    assert previews[0]["payload"]["confirmation_id"] == "[REDACTED]"
    assert len(placed) == 0


def test_explicit_order_request_previews_but_never_auto_places(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", allergens=["peanuts"], city="Bengaluru", budget=1000)

    r1 = client.post(
        "/api/agent/chat",
        headers=h,
        json={"message": "Order something spicy under 400"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["order_preview"] is not None
    assert d1["requires_confirmation"] is True
    assert d1["active_order"] is None
    assert len(client.get("/api/orders", headers=h).json()) == 0

    # Separate explicit confirmation places the order exactly once
    r2 = client.post(
        "/api/agent/chat",
        headers=h,
        json={"message": "Yes, confirm order", "session_id": d1["session_id"]},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["active_order"] is not None
    assert d2["active_order"]["status"] == "PLACED"

    events = _get_live_events(client, h)
    assert len([e for e in events if e["event_type"] == "cart_mutation"]) == 1
    assert len([e for e in events if e["event_type"] == "order_preview"]) == 1
    assert len([e for e in events if e["event_type"] == "order_placed"]) == 1


def test_unified_telemetry_no_duplicates_for_rest_and_mcp(client, make_eval_headers):
    # Pick a real open veg dish without peanuts/shellfish
    with SessionLocal() as db:
        dish = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
            .first()
        )
        assert dish is not None
        dish_id = dish.id

    # --- A. Direct REST API lifecycle ---
    h_rest, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=2000)
    r_add = client.post("/api/cart/items", headers=h_rest, json={"dish_id": dish_id, "quantity": 1})
    assert r_add.status_code == 200, r_add.text
    r_prev = client.post("/api/orders/preview", headers=h_rest, json={})
    assert r_prev.status_code == 200, r_prev.text
    cid = r_prev.json()["confirmation_id"]
    r_place = client.post("/api/orders", headers=h_rest, json={"confirmation_id": cid})
    assert r_place.status_code == 201, r_place.text
    oid = r_place.json()["id"]
    r_cancel = client.post(f"/api/orders/{oid}/cancel", headers=h_rest, json={"reason": "Regression test"})
    assert r_cancel.status_code == 200, r_cancel.text

    ev_rest = _get_live_events(client, h_rest)
    assert len([e for e in ev_rest if e["event_type"] == "cart_mutation"]) == 1
    assert len([e for e in ev_rest if e["event_type"] == "order_preview"]) == 1
    assert len([e for e in ev_rest if e["event_type"] == "order_placed"]) == 1
    assert len([e for e in ev_rest if e["event_type"] == "order_cancelled"]) == 1

    # --- B. Direct MCP tool lifecycle (isolated user) ---
    h_mcp, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=2000)
    me_mcp = client.get("/api/auth/me", headers=h_mcp)
    assert me_mcp.status_code == 200
    mcp_user_id = me_mcp.json()["id"]

    tok_owner = current_owner_user_id.set(mcp_user_id)
    tok_req = current_request_id.set("req_mcp_direct_test")
    try:
        res_add = execute_mcp_tool("add_to_cart", {"dish_id": dish_id, "quantity": 1}, user_id=mcp_user_id)
        assert res_add["ok"] is True
        res_prev = execute_mcp_tool("preview_order", {}, user_id=mcp_user_id)
        assert res_prev["ok"] is True
        res_place = execute_mcp_tool("place_order", {"confirmation_id": res_prev["confirmation_id"]}, user_id=mcp_user_id)
        assert res_place["ok"] is True
        res_cancel = execute_mcp_tool(
            "cancel_order",
            {"order_id": res_place["id"], "reason": "MCP regression test"},
            user_id=mcp_user_id,
        )
        assert res_cancel["ok"] is True
    finally:
        current_request_id.reset(tok_req)
        current_owner_user_id.reset(tok_owner)

    ev_mcp = _get_live_events(client, h_mcp)
    # Exactly one safety event per action (no duplicates between commerce.py and mcp/server.py)
    for ev_type in ("cart_mutation", "order_preview", "order_placed", "order_cancelled"):
        matching = [e for e in ev_mcp if e["event_type"] == ev_type]
        assert len(matching) == 1, f"Expected 1 {ev_type}, got {len(matching)}"
        assert matching[0]["request_id"] == "req_mcp_direct_test"

    # Cross-user isolation: REST user cannot see MCP user's events
    rest_order_ids = {e["payload"].get("order_id") for e in ev_rest if e["event_type"] == "order_placed"}
    assert res_place["id"] not in rest_order_ids


def test_blocked_cart_mutations_emit_warning_events(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", allergens=["peanuts"], city="Bengaluru", budget=1000)

    with SessionLocal() as db:
        nonveg_dish = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(True), Dish.veg_type == "nonveg")
            .first()
        )
        closed_dish = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(False))
            .first()
        )
        assert nonveg_dish is not None and closed_dish is not None
        nonveg_id = nonveg_dish.id
        closed_id = closed_dish.id

    r1 = client.post("/api/cart/items", headers=h, json={"dish_id": nonveg_id, "quantity": 1})
    assert r1.status_code == 400
    r2 = client.post("/api/cart/items", headers=h, json={"dish_id": closed_id, "quantity": 1})
    assert r2.status_code == 400

    events = _get_live_events(client, h)
    cart_muts = [e for e in events if e["event_type"] == "cart_mutation"]
    assert len(cart_muts) == 2
    assert {e["payload"]["code"] for e in cart_muts} == {"diet_violation", "restaurant_closed"}
    assert all(e["payload"]["ok"] is False for e in cart_muts)
    assert all(e["severity"] == "warning" for e in cart_muts)


def test_dashboard_helpers_timeout_and_partial_cost_accuracy():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not available for TSX helper verification")

    tsx_path = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "LiveTestingView.tsx"
    src = tsx_path.read_text(encoding="utf-8")

    # Verify required accessibility attributes exist on all dashboard controls
    for attr in [
        'id="lt-run-select"',
        'id="lt-provider"',
        'id="lt-model"',
        'id="lt-mode"',
        'id="lt-intent"',
        'id="lt-group"',
        'id="lt-custom-prompt"',
        'aria-label="Select evaluation run"',
        'htmlFor="lt-provider"',
        'htmlFor="lt-model"',
        'htmlFor="lt-mode"',
        'htmlFor="lt-intent"',
        'htmlFor="lt-group"',
        'htmlFor="lt-custom-prompt"',
    ]:
        assert attr in src, f"Missing accessibility attribute: {attr}"

    # Verify telemetry includes order_cancelled and llm_timeout/llm_error
    assert "'order_cancelled'" in src
    assert "['llm_http_response', 'llm_timeout', 'llm_error']" in src

    # Compile and execute the exact exported helper functions via frontend TypeScript compiler
    frontend_dir = tsx_path.parents[2]
    script = f"""
const fs = require('fs');
const ts = require({json.dumps(str(frontend_dir / 'node_modules' / 'typescript'))});
const src = fs.readFileSync({json.dumps(str(tsx_path))}, 'utf8');
const matchStart = src.indexOf('export function formatLastLlmStatus');
const matchEnd = src.indexOf('const severityColor =');
if (matchStart === -1 || matchEnd === -1) throw new Error('Helper functions not found');
const snippet = 'type MonitoringEvent = any;\\n' + src.slice(matchStart, matchEnd);
const js = ts.transpileModule(snippet, {{
  compilerOptions: {{ module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 }}
}}).outputText;
const mod = {{ exports: {{}} }};
new Function('exports', 'module', js)(mod.exports, mod);
const {{ formatLastLlmStatus, formatEstimatedCost }} = mod.exports;

const out = {{
  http503: formatLastLlmStatus({{ event_type: 'llm_http_response', payload: {{ status_code: 503 }} }}),
  timeout: formatLastLlmStatus({{ event_type: 'llm_timeout', payload: {{ error: 'ReadTimeout' }} }}),
  error: formatLastLlmStatus({{ event_type: 'llm_error', payload: {{ reason: 'connection_reset' }} }}),
  partialCost: formatEstimatedCost({{
    actualProvider: 'local_rule_engine',
    reportedCost: 0,
    sawRealTokens: true,
    fallbackCount: 1,
    hasAnyEvents: true,
  }}),
  unknownCost: formatEstimatedCost({{
    actualProvider: 'local_rule_engine',
    reportedCost: 0,
    sawRealTokens: false,
    fallbackCount: 1,
    hasAnyEvents: true,
  }}),
  localCost: formatEstimatedCost({{
    actualProvider: 'local_rule_engine',
    reportedCost: 0,
    sawRealTokens: false,
    fallbackCount: 0,
    hasAnyEvents: true,
  }}),
  realCost: formatEstimatedCost({{
    actualProvider: 'gemini:gemini-4-hydrogen',
    reportedCost: 0.000412,
    sawRealTokens: true,
    fallbackCount: 0,
    hasAnyEvents: true,
  }}),
}};
console.log(JSON.stringify(out));
"""
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    res = json.loads(proc.stdout.strip())

    assert res["http503"] == "HTTP 503"
    assert res["timeout"] == "TIMEOUT (ReadTimeout)"
    assert res["error"] == "ERROR (connection_reset)"

    assert res["partialCost"]["text"] == "— (partial)"
    assert res["partialCost"]["isPartialOrUnknown"] is True
    assert "$0.000000" not in res["partialCost"]["text"]

    assert res["unknownCost"]["text"] == "— (unknown)"
    assert res["unknownCost"]["isPartialOrUnknown"] is True
    assert "$0.000000" not in res["unknownCost"]["text"]

    assert res["localCost"]["text"] == "$0.00 (local)"
    assert res["localCost"]["isPartialOrUnknown"] is False

    assert res["realCost"]["text"] == "$0.000412"
    assert res["realCost"]["isPartialOrUnknown"] is False
