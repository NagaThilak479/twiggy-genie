"""M3: Authenticated remote MCP server (/mcp) end-to-end tests."""

from __future__ import annotations

import json

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _mcp_call(client, headers, method, params=None):
    return client.post(
        "/mcp",
        headers={**headers, "Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
    )


def _extract_tool_json(resp):
    body = resp.json()
    assert "result" in body, body
    content = body["result"].get("content", [])
    assert content, body
    return json.loads(content[0]["text"])


def test_mcp_requires_bearer_auth(client):
    r_missing = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r_missing.status_code == 401

    r_bad = client.post(
        "/mcp",
        headers={"Authorization": "Bearer invalid.token"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert r_bad.status_code == 401


def test_mcp_exposes_exact_8_tools_and_full_order_flow(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=["peanuts"], city="Bengaluru", budget=1000)

    # 1. tools/list
    lt = _mcp_call(client, headers, "tools/list")
    assert lt.status_code == 200
    names = {t["name"] for t in lt.json()["result"]["tools"]}
    assert names == EXPECTED_TOOLS

    # 2. search_restaurants
    sr = _extract_tool_json(_mcp_call(client, headers, "tools/call", {"name": "search_restaurants", "arguments": {"max_price": 350, "limit": 5}}))
    assert sr["ok"] is True
    assert sr["count"] > 0

    # 3. get_menu on R001
    gm = _extract_tool_json(_mcp_call(client, headers, "tools/call", {"name": "get_menu", "arguments": {"restaurant_id": "R001"}}))
    assert gm["ok"] is True
    assert gm["restaurant"]["id"] == "R001"
    assert gm["dish_count"] == 25

    # 4. add_to_cart D0001
    ac = _extract_tool_json(_mcp_call(client, headers, "tools/call", {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}}))
    assert ac["ok"] is True
    assert ac["item_count"] == 1

    # 5. view_cart
    vc = _extract_tool_json(_mcp_call(client, headers, "tools/call", {"name": "view_cart", "arguments": {}}))
    assert vc["ok"] is True
    assert vc["item_count"] == 1

    # 6. preview_order
    pv = _extract_tool_json(_mcp_call(client, headers, "tools/call", {"name": "preview_order", "arguments": {}}))
    assert pv["ok"] is True
    cid = pv["confirmation_id"]
    assert cid.startswith("cfm_")

    # 7. place_order
    po = _extract_tool_json(_mcp_call(client, headers, "tools/call", {"name": "place_order", "arguments": {"confirmation_id": cid}}))
    assert po["ok"] is True
    oid = po["id"]
    assert po["status"] == "PLACED"

    # 8. track_order
    tr = _extract_tool_json(_mcp_call(client, headers, "tools/call", {"name": "track_order", "arguments": {"order_id": oid}}))
    assert tr["ok"] is True
    assert tr["order_id"] == oid

    # 9. cancel_order
    co = _extract_tool_json(_mcp_call(client, headers, "tools/call", {"name": "cancel_order", "arguments": {"order_id": oid, "reason": "MCP test"}}))
    assert co["ok"] is True
    assert co["status"] == "CANCELLED"
