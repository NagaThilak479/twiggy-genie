"""Live external MCP integration verification using the official MCP Python SDK client.

Starts a real uvicorn HTTP server on a local port, obtains fresh evaluation tokens
via POST /api/eval/token, and connects official streamable_http_client + ClientSession
instances over real TCP HTTP to verify:
  - Unauthenticated & invalid token rejection (HTTP 401)
  - Connection & initialize handshake
  - Tool discovery (exact 8 tools + input schemas)
  - Execution of all 8 tools end-to-end
  - Multi-user isolation between two independent authenticated MCP sessions
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BACKEND_DIR = Path(__file__).resolve().parent.parent
PORT = 8765
BASE_URL = f"http://127.0.0.1:{PORT}"
MCP_URL = f"{BASE_URL}/mcp"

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


def _wait_for_server(timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(f"{BASE_URL}/health", timeout=2.0)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.4)
    raise RuntimeError("uvicorn server did not become healthy in time")


def _parse_call_result(res) -> dict:
    assert res.content, f"Empty tool content: {res}"
    return json.loads(res.content[0].text)


async def _run_client_checks() -> dict:
    report: dict = {"checks": []}

    def record(name: str, ok: bool, detail: str):
        report["checks"].append({"check": name, "passed": ok, "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        if not ok:
            raise AssertionError(f"{name} failed: {detail}")

    async with httpx.AsyncClient(timeout=15.0) as http:
        # 1. Verify /api/eval/token over real HTTP
        r_a = await http.post(
            f"{BASE_URL}/api/eval/token",
            json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 1000},
        )
        r_b = await http.post(
            f"{BASE_URL}/api/eval/token",
            json={"diet": "veg", "allergens": ["dairy"], "city": "Chennai", "budget": 1000},
        )
        tok_a = r_a.json()["token"]
        tok_b = r_b.json()["token"]
        record("eval_token_real_http", r_a.status_code == 200 and tok_a != tok_b, "2 distinct tokens issued")

        # 2. Verify missing & invalid bearer tokens return 401
        u1 = await http.post(MCP_URL, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        u2 = await http.post(
            MCP_URL,
            headers={"Authorization": "Bearer not-a-valid-jwt"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        record("mcp_rejects_unauthenticated", u1.status_code == 401 and u2.status_code == 401, f"missing={u1.status_code}, invalid={u2.status_code}")

    # 3. Official MCP Python SDK Streamable HTTP Client — User A
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {tok_a}"}, timeout=20.0) as hc_a:
        async with streamable_http_client(MCP_URL, http_client=hc_a) as (read_a, write_a):
            async with ClientSession(read_a, write_a) as session_a:
                init_a = await session_a.initialize()
                record("mcp_initialize_handshake", True, f"server={init_a.server_info.name} v{init_a.server_info.version}")

                tools_resp = await session_a.list_tools()
                tool_names = {t.name for t in tools_resp.tools}
                record("mcp_tool_discovery_exact_8", tool_names == EXPECTED_TOOLS, f"tools={sorted(tool_names)}")

                # Verify input schemas exist for every tool
                schemas_ok = all(
                    isinstance(getattr(t, "input_schema", None) or getattr(t, "inputSchema", None), dict)
                    and (getattr(t, "input_schema", None) or getattr(t, "inputSchema", None)).get("type") == "object"
                    for t in tools_resp.tools
                )
                record("mcp_input_schemas_valid", schemas_ok, f"all {len(tools_resp.tools)} tools have object JSON schemas")

                # Execute all 8 tools end-to-end
                sr = _parse_call_result(await session_a.call_tool("search_restaurants", {"max_price": 350, "limit": 5}))
                record("tool_search_restaurants", sr.get("ok") is True and sr.get("count", 0) > 0, f"count={sr.get('count')}")

                gm = _parse_call_result(await session_a.call_tool("get_menu", {"restaurant_id": "R001"}))
                record("tool_get_menu_R001", gm.get("ok") is True and gm.get("dish_count") == 25, f"dishes={gm.get('dish_count')}")

                ac = _parse_call_result(await session_a.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}))
                record("tool_add_to_cart_D0001", ac.get("ok") is True and ac.get("item_count") == 1, f"total=₹{ac.get('total')}")

                vc = _parse_call_result(await session_a.call_tool("view_cart", {}))
                record("tool_view_cart", vc.get("ok") is True and vc.get("item_count") == 1, f"items={vc.get('item_count')}")

                pv = _parse_call_result(await session_a.call_tool("preview_order", {}))
                cid_a = pv.get("confirmation_id")
                record("tool_preview_order", pv.get("ok") is True and bool(cid_a), f"cid={str(cid_a)[:16]}... total=₹{pv.get('total')}")

                po = _parse_call_result(await session_a.call_tool("place_order", {"confirmation_id": cid_a}))
                oid_a = po.get("id")
                record("tool_place_order", po.get("ok") is True and po.get("status") == "PLACED", f"order_id={oid_a}")

                tr = _parse_call_result(await session_a.call_tool("track_order", {"order_id": oid_a}))
                record("tool_track_order", tr.get("ok") is True and tr.get("order_id") == oid_a, f"status={tr.get('status')}")

                # Verify User B isolation via second independent MCP session
                async with httpx.AsyncClient(headers={"Authorization": f"Bearer {tok_b}"}, timeout=20.0) as hc_b:
                    async with streamable_http_client(MCP_URL, http_client=hc_b) as (read_b, write_b):
                        async with ClientSession(read_b, write_b) as session_b:
                            await session_b.initialize()
                            vb = _parse_call_result(await session_b.call_tool("view_cart", {}))
                            tb = _parse_call_result(await session_b.call_tool("track_order", {"order_id": oid_a}))
                            cb = _parse_call_result(await session_b.call_tool("cancel_order", {"order_id": oid_a}))
                            isolated = (
                                vb.get("item_count") == 0
                                and tb.get("ok") is False
                                and tb.get("code") == "forbidden_order_access"
                                and cb.get("ok") is False
                                and cb.get("code") == "forbidden_order_access"
                            )
                            record("mcp_multi_user_isolation", isolated, f"b_cart={vb.get('item_count')}, b_track={tb.get('code')}, b_cancel={cb.get('code')}")

                # Finally User A cancels their own order
                ca = _parse_call_result(await session_a.call_tool("cancel_order", {"order_id": oid_a, "reason": "External MCP verification complete"}))
                record("tool_cancel_order", ca.get("ok") is True and ca.get("status") == "CANCELLED", f"refund=₹{ca.get('refund_amount')}")

    return report


def main() -> None:
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"],
        cwd=str(BACKEND_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        _wait_for_server()
        report = asyncio.run(_run_client_checks())
        print(f"\nALL {len(report['checks'])} EXTERNAL MCP CLIENT CHECKS PASSED.")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
