# Twiggy Genie — Production Smoke Test Guide

Use [production_smoke_test.py](./backend/scripts/production_smoke_test.py) to verify every mandatory API, security, isolation, and MCP contract against any live HTTPS deployment (or local server).

## Quick Run

### Against Deployed Render Backend
```bash
python backend/scripts/production_smoke_test.py --base-url https://<your-render-service>.onrender.com
```

### Against Local Server
```bash
# Terminal 1
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Terminal 2
python backend/scripts/production_smoke_test.py --base-url http://127.0.0.1:8000
```

> If Render's free tier is waking from sleep, pass `--timeout 90` to allow cold-start time.

## Checks Executed (11 Total)

| Check ID | Endpoint / Protocol | Pass Condition |
| --- | --- | --- |
| `1_health_endpoint` | `GET /health` | HTTP `200`, `status="ok"`, `restaurants=120`, `dishes=3000` |
| `2_eval_token_contract` | `POST /api/eval/token` (×2) | HTTP `200`, two distinct JWT Bearer tokens issued |
| `3_authenticated_restaurant_search` | `GET /api/restaurants?max_price=400&open_only=true&limit=10` | HTTP `200`, `count > 0` |
| `4_menu_retrieval_R001` | `GET /api/restaurants/R001/menu` | HTTP `200`, `dish_count == 25` |
| `5_cart_creation_D0001` | `POST /api/cart/items` (`D0001`) | HTTP `200`, `item_count == 1` |
| `6_order_preview` | `POST /api/orders/preview` | HTTP `200`, `confirmation_id` starts with `cfm_` |
| `7_order_placement` | `POST /api/orders` | HTTP `201`, `status == "PLACED"`, non-empty `order_id` |
| `8_confirmation_replay_rejected` | `POST /api/orders` (reuse `cfm_...`) | HTTP `409` (`reused_confirmation_id`) |
| `9_multi_user_isolation` | User B calls `/api/cart`, `/track`, `/cancel` on User A | `b_cart_items == 0`, `b_track == 403`, `b_cancel == 403` |
| `10a_mcp_auth_enforced` | `POST /mcp` (missing & invalid Bearer token) | Both return HTTP `401` |
| `10b_mcp_streamable_http_discovery` | Official MCP `streamable_http_client` + `ClientSession` | `initialize` succeeds, exact 8 tools discovered, `get_menu(R001)` returns 25 dishes |

After verification, the script automatically clears User A's test cart and cancels User A's smoke-test order so no stray test orders stay active.

## Manual `curl` Quick Checks (Optional)

```bash
BASE="https://<your-render-service>.onrender.com"

# 1. Health
curl -s "$BASE/health"

# 2. Eval token
TOKEN=$(curl -s -X POST "$BASE/api/eval/token" \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Chennai","budget":500}' | python -c "import sys,json; print(json.load(sys.stdin)['token'])")

# 3. Search restaurants
curl -s "$BASE/api/restaurants?max_price=300" -H "Authorization: Bearer $TOKEN"

# 4. MCP unauthenticated rejection (expect 401)
curl -i -X POST "$BASE/mcp" -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## External MCP Inspector UI Check

1. Run `npx @modelcontextprotocol/inspector` on your workstation.
2. Select transport **Streamable HTTP**.
3. Enter URL: `https://<your-render-service>.onrender.com/mcp`.
4. Add header: `Authorization: Bearer <TOKEN_FROM_POST_API_EVAL_TOKEN>`.
5. Click **Connect** → **List Tools** → confirm all 8 tools appear and execute `get_menu` with `{"restaurant_id": "R001"}`.

## Troubleshooting

- **HTTP `502`/`504` on first request:** Render free tier cold start — wait 30–50s and retry with `--timeout 90`.
- **CORS error in browser:** Verify `CORS_ORIGINS` on Render matches the exact Vercel URL (including `https://`, no trailing slash).
- **`401` on valid token after restart:** Confirm `JWT_SECRET_KEY` is explicitly configured in Render Environment and did not rotate.
- **`restaurants: 0` on `/health`:** Check Render startup logs to confirm `python backend/scripts/seed_db.py` ran and `dataset/twiggy_genie_v1/` was present at repo root.
