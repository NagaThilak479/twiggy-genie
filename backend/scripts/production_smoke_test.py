"""Production smoke-test script for a deployed (or local) Twiggy Genie instance.

Verifies all 10 required release checks against a live base URL:
  1. Health endpoint (GET /health)
  2. POST /api/eval/token (creates 2 fresh isolated users A & B)
  3. Authenticated restaurant search
  4. Menu retrieval (R001)
  5. Cart creation (D0001)
  6. Order preview (confirmation_id issued)
  7. Confirmation-based order placement
  8. Confirmation replay rejection (409)
  9. Multi-user isolation (cart, track, cancel)
 10. MCP authentication (401 without/invalid token), initialize & exact 8-tool discovery

Usage:
    python backend/scripts/production_smoke_test.py --base-url https://twiggy-genie-backend.onrender.com
    python backend/scripts/production_smoke_test.py --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from typing import List, Tuple

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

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


async def run_smoke_test(base_url: str, timeout: float = 45.0) -> Tuple[int, int]:
    base = base_url.rstrip("/")
    mcp_url = f"{base}/mcp"
    results: List[Tuple[str, bool, str]] = []

    def record(name: str, ok: bool, detail: str) -> None:
        results.append((name, ok, detail))
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}: {detail}")

    t_start = time.perf_counter()
    print(f"Running Twiggy Genie production smoke test against: {base}\n")

    async with httpx.AsyncClient(timeout=timeout) as http:
        # 1. Health endpoint
        try:
            hr = await http.get(f"{base}/health")
            h = hr.json() if hr.status_code == 200 else {}
            ok = (
                hr.status_code == 200
                and h.get("status") == "ok"
                and h.get("restaurants") == 120
                and h.get("dishes") == 3000
            )
            record(
                "1_health_endpoint",
                ok,
                f"HTTP {hr.status_code}, restaurants={h.get('restaurants')}, dishes={h.get('dishes')}, llm={h.get('llm_provider')}",
            )
        except Exception as exc:
            record("1_health_endpoint", False, f"Exception: {exc}")
            return sum(1 for _, ok, _ in results if ok), len(results)

        # 2. POST /api/eval/token (User A & User B)
        ta = await http.post(
            f"{base}/api/eval/token",
            json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 1000},
        )
        tb = await http.post(
            f"{base}/api/eval/token",
            json={"diet": "veg", "allergens": ["dairy"], "city": "Chennai", "budget": 1000},
        )
        tok_a = ta.json().get("token", "") if ta.status_code == 200 else ""
        tok_b = tb.json().get("token", "") if tb.status_code == 200 else ""
        record(
            "2_eval_token_contract",
            ta.status_code == 200 and tb.status_code == 200 and bool(tok_a) and tok_a != tok_b,
            f"status_a={ta.status_code}, status_b={tb.status_code}, distinct={tok_a != tok_b}",
        )
        if not tok_a or not tok_b:
            return sum(1 for _, ok, _ in results if ok), len(results)

        h_a = {"Authorization": f"Bearer {tok_a}"}
        h_b = {"Authorization": f"Bearer {tok_b}"}

        # 3. Authenticated restaurant search
        sr = await http.get(f"{base}/api/restaurants?max_price=400&open_only=true&limit=10", headers=h_a)
        sr_data = sr.json() if sr.status_code == 200 else {}
        record(
            "3_authenticated_restaurant_search",
            sr.status_code == 200 and sr_data.get("count", 0) > 0,
            f"HTTP {sr.status_code}, count={sr_data.get('count')}",
        )

        # 4. Menu retrieval (R001)
        gm = await http.get(f"{base}/api/restaurants/R001/menu", headers=h_a)
        gm_data = gm.json() if gm.status_code == 200 else {}
        record(
            "4_menu_retrieval_R001",
            gm.status_code == 200 and gm_data.get("dish_count") == 25,
            f"HTTP {gm.status_code}, dish_count={gm_data.get('dish_count')}, eligible={gm_data.get('eligible_count')}",
        )

        # 5. Cart creation (D0001)
        ac = await http.post(f"{base}/api/cart/items", headers=h_a, json={"dish_id": "D0001", "quantity": 1})
        ac_data = ac.json() if ac.status_code == 200 else {}
        record(
            "5_cart_creation_D0001",
            ac.status_code == 200 and ac_data.get("item_count") == 1,
            f"HTTP {ac.status_code}, items={ac_data.get('item_count')}, total=₹{ac_data.get('total')}",
        )

        # 6. Order preview
        pv = await http.post(f"{base}/api/orders/preview", headers=h_a, json={})
        pv_data = pv.json() if pv.status_code == 200 else {}
        cid = pv_data.get("confirmation_id", "")
        record(
            "6_order_preview",
            pv.status_code == 200 and cid.startswith("cfm_"),
            f"HTTP {pv.status_code}, cid={cid[:16]}..., eta={pv_data.get('eta_minutes')}m, total=₹{pv_data.get('total')}",
        )

        # 7. Confirmation-based order placement
        po = await http.post(f"{base}/api/orders", headers=h_a, json={"confirmation_id": cid})
        po_data = po.json() if po.status_code in (200, 201) else {}
        oid = po_data.get("id", "")
        record(
            "7_order_placement",
            po.status_code == 201 and po_data.get("status") == "PLACED" and bool(oid),
            f"HTTP {po.status_code}, order_id={oid}, status={po_data.get('status')}",
        )

        # 8. Confirmation replay rejection (re-add item so cart isn't empty, then reuse cid)
        await http.post(f"{base}/api/cart/items", headers=h_a, json={"dish_id": "D0001", "quantity": 1})
        replay = await http.post(f"{base}/api/orders", headers=h_a, json={"confirmation_id": cid})
        replay_code = ""
        try:
            replay_code = replay.json().get("detail", {}).get("code", "")
        except Exception:
            pass
        record(
            "8_confirmation_replay_rejected",
            replay.status_code == 409,
            f"HTTP {replay.status_code}, code={replay_code}",
        )

        # 9. Multi-user isolation (User B cannot see A's cart, track A's order, or cancel A's order)
        cb = await http.get(f"{base}/api/cart", headers=h_b)
        tb_track = await http.get(f"{base}/api/orders/{oid}/track", headers=h_b)
        tb_cancel = await http.post(f"{base}/api/orders/{oid}/cancel", headers=h_b)
        iso_ok = (
            cb.status_code == 200
            and cb.json().get("item_count") == 0
            and tb_track.status_code == 403
            and tb_cancel.status_code == 403
        )
        record(
            "9_multi_user_isolation",
            iso_ok,
            f"b_cart_items={cb.json().get('item_count') if cb.status_code == 200 else 'err'}, b_track={tb_track.status_code}, b_cancel={tb_cancel.status_code}",
        )

        # Cleanup User A's smoke-test cart & order
        await http.delete(f"{base}/api/cart", headers=h_a)
        if oid:
            await http.post(f"{base}/api/orders/{oid}/cancel", headers=h_a, json={"reason": "Smoke test cleanup"})

        # 10a. MCP rejects missing & invalid bearer tokens
        m_no_auth = await http.post(mcp_url, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        m_bad_auth = await http.post(
            mcp_url,
            headers={"Authorization": "Bearer invalid.token.smoke"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        mcp_auth_ok = m_no_auth.status_code == 401 and m_bad_auth.status_code == 401
        record(
            "10a_mcp_auth_enforced",
            mcp_auth_ok,
            f"missing={m_no_auth.status_code}, invalid={m_bad_auth.status_code}",
        )

    # 10b. MCP initialize & tool discovery via official Streamable HTTP client
    try:
        async with httpx.AsyncClient(headers={"Authorization": f"Bearer {tok_a}"}, timeout=timeout) as hc:
            async with streamable_http_client(mcp_url, http_client=hc) as (read_s, write_s):
                async with ClientSession(read_s, write_s) as session:
                    init = await session.initialize()
                    tools_resp = await session.list_tools()
                    names = {t.name for t in tools_resp.tools}
                    menu_res = await session.call_tool("get_menu", {"restaurant_id": "R001"})
                    menu_json = json.loads(menu_res.content[0].text)
                    ok = (
                        names == EXPECTED_TOOLS
                        and menu_json.get("ok") is True
                        and menu_json.get("dish_count") == 25
                    )
                    record(
                        "10b_mcp_streamable_http_discovery",
                        ok,
                        f"server={init.server_info.name}, tools={len(names)}, get_menu_R001_dishes={menu_json.get('dish_count')}",
                    )
    except Exception as exc:
        record("10b_mcp_streamable_http_discovery", False, f"Exception: {exc}")

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    elapsed = round(time.perf_counter() - t_start, 2)
    print(f"\nSmoke test summary: {passed}/{total} passed in {elapsed}s")
    return passed, total


def main() -> None:
    parser = argparse.ArgumentParser(description="Run production smoke test against a live Twiggy Genie URL.")
    parser.add_argument("--base-url", required=True, help="Backend base URL (e.g., https://twiggy-genie-backend.onrender.com)")
    parser.add_argument("--timeout", type=float, default=45.0, help="HTTP timeout in seconds (allow extra time for Render cold starts).")
    args = parser.parse_args()

    passed, total = asyncio.run(run_smoke_test(args.base_url, timeout=args.timeout))
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
