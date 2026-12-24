"""Regression tests for the four post-Chrome verification fixes:
1. Performance Monitor: never shows $0.000000 mid-retry / unknown; preserves partial token & cost accounting.
2. My Live Traffic: scopes status/fallback/partial/cost to the latest request and clears stale state on new runs.
3. Cart replacement safety: same-restaurant and cross-restaurant replace_cart=True vs False + validation rollback.
4. Genie chat input accessibility attributes in App.tsx.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest

from app.agent import llm_provider
from app.agent.llm_provider import LLMProviderError
from app.config import get_settings
from app.database import SessionLocal
from app.models.entities import Dish, Restaurant


def _find_two_veg_dishes_same_rest_and_one_other():
    with SessionLocal() as db:
        open_rests = db.query(Restaurant).filter(Restaurant.is_open.is_(True)).all()
        first_pair = None
        other_dish = None
        for r in open_rests:
            veg_dishes = (
                db.query(Dish)
                .filter(Dish.restaurant_id == r.id, Dish.veg_type == "veg")
                .order_by(Dish.id.asc())
                .all()
            )
            if first_pair is None and len(veg_dishes) >= 2:
                first_pair = (r.id, veg_dishes[0].id, veg_dishes[1].id)
            elif first_pair is not None and r.id != first_pair[0] and veg_dishes:
                other_dish = (r.id, veg_dishes[0].id)
                break
        closed_dish = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(False))
            .first()
        )
        nonveg_dish = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(True), Dish.veg_type == "nonveg")
            .first()
        )
        assert first_pair and other_dish and closed_dish and nonveg_dish
        return first_pair, other_dish, closed_dish.id, nonveg_dish.id


def test_cart_replacement_safety_same_and_cross_restaurant(client, make_eval_headers):
    (rest_a, dish_a1, dish_a2), (rest_b, dish_b1), closed_id, nonveg_id = _find_two_veg_dishes_same_rest_and_one_other()
    h, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=5000)

    # 1. Add first dish at Restaurant A
    r1 = client.post("/api/cart/items", headers=h, json={"dish_id": dish_a1, "quantity": 1})
    assert r1.status_code == 200
    assert r1.json()["item_count"] == 1

    # 2. Add second dish at SAME Restaurant A with replace_cart=false (default) -> PRESERVES existing item
    r2 = client.post("/api/cart/items", headers=h, json={"dish_id": dish_a2, "quantity": 1})
    assert r2.status_code == 200
    assert r2.json()["item_count"] == 2
    assert {i["dish_id"] for i in r2.json()["items"]} == {dish_a1, dish_a2}

    # 3. Attempt cross-restaurant add with replace_cart=false -> 409 and PRESERVES existing items
    r3 = client.post("/api/cart/items", headers=h, json={"dish_id": dish_b1, "quantity": 1})
    assert r3.status_code == 409
    assert client.get("/api/cart", headers=h).json()["item_count"] == 2

    # 4. Attempt replace_cart=true with INVALID dishes (closed & diet violation) -> PRESERVES existing items
    assert client.post("/api/cart/items?replace_cart=true", headers=h, json={"dish_id": closed_id, "quantity": 1}).status_code == 400
    assert client.post("/api/cart/items?replace_cart=true", headers=h, json={"dish_id": nonveg_id, "quantity": 1}).status_code == 400
    assert {i["dish_id"] for i in client.get("/api/cart", headers=h).json()["items"]} == {dish_a1, dish_a2}

    # 5. Explicit replace_cart=true at SAME Restaurant A -> REPLACES cart cleanly (only dish_a2 remains!)
    r5 = client.post("/api/cart/items?replace_cart=true", headers=h, json={"dish_id": dish_a2, "quantity": 1})
    assert r5.status_code == 200
    body5 = r5.json()
    assert body5["restaurant_id"] == rest_a
    assert body5["item_count"] == 1
    assert [i["dish_id"] for i in body5["items"]] == [dish_a2]

    # 6. Explicit replace_cart=true at DIFFERENT Restaurant B -> REPLACES cart cleanly
    r6 = client.post("/api/cart/items?replace_cart=true", headers=h, json={"dish_id": dish_b1, "quantity": 1})
    assert r6.status_code == 200
    body6 = r6.json()
    assert body6["restaurant_id"] == rest_b
    assert body6["item_count"] == 1
    assert [i["dish_id"] for i in body6["items"]] == [dish_b1]

    # Verify telemetry recorded replaced_existing accurately
    evs = client.get("/api/monitoring/live/events?after_id=0", headers=h).json()
    ok_muts = [e["payload"] for e in evs if e["event_type"] == "cart_mutation" and e["payload"].get("ok") is True]
    assert ok_muts[0]["replaced_existing"] is False
    assert ok_muts[1]["replaced_existing"] is False
    assert ok_muts[2]["replaced_existing"] is True
    assert ok_muts[2]["previous_item_count"] == 2
    assert ok_muts[3]["replaced_existing"] is True
    assert ok_muts[3]["previous_item_count"] == 1


def test_genie_explicit_order_preserves_same_restaurant_cart_unless_replace_requested(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=5000)
    (rest_a, dish_a1, _), _, _, _ = _find_two_veg_dishes_same_rest_and_one_other()

    # Pre-populate cart with dish_a1
    r_pre = client.post("/api/cart/items", headers=h, json={"dish_id": dish_a1, "quantity": 1})
    assert r_pre.status_code == 200

    # Ask Genie to add another specific dish without saying "replace" -> must keep dish_a1 or reject cross-rest (never wipe!)
    r_chat = client.post("/api/agent/chat", headers=h, json={"message": f"Order from {rest_a}"})
    assert r_chat.status_code == 200
    cart_after = client.get("/api/cart", headers=h).json()
    assert any(i["dish_id"] == dish_a1 for i in cart_after["items"])


def test_gemini_partial_tokens_and_cost_preserved_on_mid_loop_failure(client, make_eval_headers, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-unit-test-only")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    get_settings.cache_clear()

    round_num = {"n": 0}

    def fake_post_with_retry(*args, **kwargs):
        round_num["n"] += 1
        if round_num["n"] == 1:
            return httpx.Response(
                200,
                json={
                    "usageMetadata": {"promptTokenCount": 1200, "candidatesTokenCount": 80},
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"functionCall": {"name": "search_restaurants", "args": {"city": "Chennai", "veg_only": True}}}
                                ]
                            }
                        }
                    ],
                },
            )
        raise LLMProviderError(provider="gemini", reason="timeout", message="ReadTimeout on round 2")

    monkeypatch.setattr(llm_provider, "_gemini_post_with_retry", fake_post_with_retry)
    try:
        h, _ = make_eval_headers(diet="veg", city="Chennai", budget=500)
        resp = client.post(
            "/api/agent/chat",
            headers=h,
            json={"message": "Find vegetarian restaurants in Chennai"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["fallback_used"] is True
        assert data["fallback_reason"] == "timeout"
        assert data["estimated_cost_usd"] > 0.0

        evs = client.get("/api/monitoring/live/events?after_id=0", headers=h).json()
        fb_ev = next(e for e in evs if e["event_type"] == "llm_fallback")
        assert fb_ev["payload"]["partial_input_tokens"] == 1200
        assert fb_ev["payload"]["partial_output_tokens"] == 80
        assert fb_ev["payload"]["partial_estimated_cost_usd"] > 0

        done_ev = next(e for e in evs if e["event_type"] == "request_completed")
        assert done_ev["payload"]["cost_is_partial"] is True
        assert done_ev["payload"]["partial_input_tokens"] == 1200
        assert done_ev["payload"]["partial_output_tokens"] == 80
        assert done_ev["payload"]["estimated_cost_usd"] > 0
    finally:
        get_settings.cache_clear()


def test_frontend_performance_monitor_live_scoping_and_chat_a11y():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not available for TSX verification")

    root = Path(__file__).resolve().parents[2]
    app_tsx = (root / "frontend" / "src" / "App.tsx").read_text(encoding="utf-8")
    for attr in [
        'id="genie-chat-input"',
        'name="message"',
        'aria-label="Message Genie"',
        'htmlFor="genie-chat-input"',
    ]:
        assert attr in app_tsx, f"Missing Genie chat accessibility attribute: {attr}"

    lt_path = root / "frontend" / "src" / "components" / "LiveTestingView.tsx"
    lt_src = lt_path.read_text(encoding="utf-8")
    assert "setEvents([])" in lt_src and "seenIdsRef.current = new Set()" in lt_src

    frontend_dir = root / "frontend"
    script = f"""
const fs = require('fs');
const ts = require({json.dumps(str(frontend_dir / 'node_modules' / 'typescript'))});
const src = fs.readFileSync({json.dumps(str(lt_path))}, 'utf8');
const start = src.indexOf('export function formatLastLlmStatus');
const end = src.indexOf('const severityColor =');
if (start === -1 || end === -1) throw new Error('Helpers not found');
const snippet = 'type MonitoringEvent = any;\\n' + src.slice(start, end);
const js = ts.transpileModule(snippet, {{
  compilerOptions: {{ module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 }}
}}).outputText;
const mod = {{ exports: {{}} }};
new Function('exports', 'module', js)(mod.exports, mod);
const {{ formatEstimatedCost, deriveLatestRequestState }} = mod.exports;

const costResults = {{
  inFlightZero: formatEstimatedCost({{
    actualProvider: 'gemini',
    reportedCost: 0,
    sawRealTokens: true,
    fallbackCount: 0,
    hasAnyEvents: true,
    inFlight: true,
  }}),
  inFlightPartial: formatEstimatedCost({{
    actualProvider: 'gemini',
    reportedCost: 0.000123,
    sawRealTokens: true,
    fallbackCount: 0,
    hasAnyEvents: true,
    inFlight: true,
  }}),
  fallbackWithCost: formatEstimatedCost({{
    actualProvider: 'local_rule_engine',
    reportedCost: 0.00025,
    sawRealTokens: true,
    fallbackCount: 1,
    hasAnyEvents: true,
    costIsPartial: true,
  }}),
  fallbackNoCost: formatEstimatedCost({{
    actualProvider: 'local_rule_engine',
    reportedCost: 0,
    sawRealTokens: true,
    fallbackCount: 1,
    hasAnyEvents: true,
  }}),
  externalUnknownZero: formatEstimatedCost({{
    actualProvider: 'gemini',
    reportedCost: 0,
    sawRealTokens: true,
    fallbackCount: 0,
    hasAnyEvents: true,
  }}),
  pureLocal: formatEstimatedCost({{
    actualProvider: 'local_rule_engine',
    reportedCost: 0,
    sawRealTokens: false,
    fallbackCount: 0,
    hasAnyEvents: true,
  }}),
}};

const events = [
  {{ id: 1, request_id: 'req_1', event_type: 'request_started', payload: {{ requested_provider: 'gemini' }} }},
  {{ id: 2, request_id: 'req_1', event_type: 'llm_http_response', payload: {{ status_code: 503 }} }},
  {{ id: 3, request_id: 'req_1', event_type: 'llm_timeout', payload: {{ error: 'ReadTimeout' }} }},
  {{ id: 4, request_id: 'req_1', event_type: 'llm_fallback', payload: {{ requested_provider: 'gemini', reason: 'timeout' }} }},
  {{ id: 5, request_id: 'req_1', event_type: 'request_completed', payload: {{ actual_provider: 'local_rule_engine', cost_is_partial: true }} }},
  // Newer healthy request clears stale fallback banner and status
  {{ id: 6, request_id: 'req_2', event_type: 'request_started', payload: {{ requested_provider: 'gemini' }} }},
  {{ id: 7, request_id: 'req_2', event_type: 'llm_http_response', payload: {{ status_code: 200, input_tokens: 1000, output_tokens: 50 }} }},
  {{ id: 8, request_id: 'req_2', event_type: 'request_completed', payload: {{ actual_provider: 'gemini:gemini-4-hydrogen', estimated_cost_usd: 0.00012 }} }},
];
const afterHealthy = deriveLatestRequestState(events);

// Third in-flight retrying request must NOT inherit req_2 completion
const eventsInFlight = [
  ...events,
  {{ id: 9, request_id: 'req_3', event_type: 'request_started', payload: {{ requested_provider: 'gemini' }} }},
  {{ id: 10, request_id: 'req_3', event_type: 'llm_retry', payload: {{ provider: 'gemini', status_code: 429 }} }},
];
const duringRetry = deriveLatestRequestState(eventsInFlight);

console.log(JSON.stringify({{ costResults, afterHealthy, duringRetry }}));
"""
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    out = json.loads(proc.stdout.strip())

    cr = out["costResults"]
    assert cr["inFlightZero"]["text"] == "— (pending)"
    assert "$0.000000" not in cr["inFlightZero"]["text"]
    assert cr["inFlightPartial"]["text"] == "~$0.000123 (partial)"
    assert cr["fallbackWithCost"]["text"] == "~$0.000250 (partial)"
    assert cr["fallbackNoCost"]["text"] == "— (partial)"
    assert cr["externalUnknownZero"]["text"] == "— (unknown)"
    assert "$0.000000" not in cr["externalUnknownZero"]["text"]
    assert cr["pureLocal"]["text"] == "$0.00 (local)"

    ah = out["afterHealthy"]
    assert ah["latestReqId"] == "req_2"
    assert ah.get("lastFallback") is None
    assert ah["lastLlm"]["payload"]["status_code"] == 200
    assert ah["inFlight"] is False

    dr = out["duringRetry"]
    assert dr["latestReqId"] == "req_3"
    assert dr["inFlight"] is True
    assert dr.get("lastReqDone") is None
    assert dr["latestRetries"] == 1
