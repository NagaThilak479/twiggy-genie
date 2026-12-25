# Twiggy Genie — Post-Deployment Test Checklist

**Execution Status:** **NOT TESTED** (public URLs do not exist yet; blocked at Phase 1).  
Every item below stays **NOT TESTED** until executed against the real public HTTPS endpoints.

---

## 1. Automated Backend & MCP Smoke Test (Run After Phase 3)

```powershell
cd D:\Accio\twiggy-genie
python backend/scripts/production_smoke_test.py --base-url https://<ACTUAL_BACKEND_URL>
```

Verifies:
- [ ] `GET /health` → `200`, `restaurants=120`, `dishes=3000`, `llm_provider=gemini`
- [ ] `POST /api/eval/token` creates 2 fresh isolated users (A & B)
- [ ] Authenticated restaurant search returns results
- [ ] Menu retrieval for `R001` returns `25` dishes
- [ ] Cart creation (`D0001`) succeeds
- [ ] Order preview issues user-bound, expiring `confirmation_id`
- [ ] Confirmation-based order placement succeeds
- [ ] Confirmation replay rejected (`409`)
- [ ] Multi-user isolation enforced (cart, tracking, cancel)
- [ ] MCP Streamable HTTP auth (`401` without/invalid token), initialize, and exact 8-tool discovery:
  `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`

---

## 2. Public End-to-End Verification (Incognito Browser — Run After Phase 4)

| # | Test Scenario | Status | Notes |
| :---: | :--- | :---: | :--- |
| 1 | Landing page loads over HTTPS with no broken images/assets | **NOT TESTED** | |
| 2 | Explore restaurants works via public API + CORS | **NOT TESTED** | |
| 3 | Open restaurant menu | **NOT TESTED** | |
| 4 | Add items to cart | **NOT TESTED** | |
| 5 | Change item quantity | **NOT TESTED** | |
| 6 | Remove and re-add items | **NOT TESTED** | |
| 7 | Ask Genie (single turn) | **NOT TESTED** | Verify real `gemini:gemini-4-hydrogen` vs fallback |
| 8 | Multi-turn conversation (context preserved) | **NOT TESTED** | |
| 9 | Restaurant discovery (read-only; no unintended cart mutation) | **NOT TESTED** | |
| 10 | Order preview (requires explicit confirmation) | **NOT TESTED** | |
| 11 | Explicit confirmation flow | **NOT TESTED** | |
| 12 | Synthetic test order creation | **NOT TESTED** | |
| 13 | My Orders view | **NOT TESTED** | |
| 14 | Tracking screen opens from OrderSuccessModal & My Orders | **NOT TESTED** | |
| 15 | Leaflet + OpenStreetMap map renders | **NOT TESTED** | |
| 16 | Demo simulation moves courier, updates ETA/timeline, stops on delivered | **NOT TESTED** | Clearly labeled `DEMO SIMULATION` |
| 17 | Profile view & preferences edit | **NOT TESTED** | |
| 18 | Mobile responsiveness (`390px` / `360px`) | **NOT TESTED** | |
| 19 | Authentication (register, login, logout token revocation) | **NOT TESTED** | |
| 20 | Protected developer routes (`#dev/mcp`, `#dev/live` → denied for customer) | **NOT TESTED** | |

---

## 3. Infrastructure & Persistence Verification

- [ ] **External MCP client verification** against `https://<ACTUAL_BACKEND_URL>/mcp`
- [ ] **SSE observability & tracking reconnect** (`Last-Event-ID` / `after_id`) across idle period
- [ ] **Gemini live response check** (record actual HTTP status, latency, fallback count — never count fallback as live Gemini success)
- [ ] **User isolation** across two synthetic incognito accounts
- [ ] **Database persistence across restart/scale-to-zero** (confirm synthetic order survives Cloud Run cold restart in Neon PostgreSQL)
- [ ] **Verify 0 secrets in logs** (inspect startup & runtime logs for leaked `DATABASE_URL`, `JWT_SECRET_KEY`, `GEMINI_API_KEY`)

