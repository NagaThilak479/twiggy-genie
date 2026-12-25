# Twiggy Genie — Demo Readiness Assessment

## Final Verdict: **`READY WITH LIMITATIONS`**

Twiggy Genie passes every local functional, security, MCP, evaluation, build, and live Chrome verification check with **zero P0/P1 defects**, **93/93 pytest**, **14/14 external MCP SDK checks**, **40/40 isolated local evaluation (`0` violations)**, and **17/17 live Chrome checks (`0` JS console errors, `0` 404s, `0` broken images)**.

It is marked **`READY WITH LIMITATIONS`** (rather than unconditional `READY`) strictly for honesty around four external/environment items:
1. **Docker build** is `BLOCKED` (Docker CLI is not installed on this Windows host).
2. **Production cloud deployment** (Neon PostgreSQL + Hugging Face Spaces + Vercel) is `NOT TESTED` in this local audit.
3. **Real physical courier device GPS** is `NOT TESTED` (the browser demo uses explicitly labeled **`DEMO SIMULATION`**; the backend partner GPS endpoint itself is verified).
4. **Upstream `gemini-4-hydrogen` latency/503 instability** caused timeouts in an earlier batch eval, though all 3 live Gemini turns succeeded during the final Chrome demonstration (`9.4s–15.1s`).

---

## Verified Demo Account & Dish (Real Catalog Data)

- **Profile:** City `Chennai` · Diet `veg` · Allergens `["peanut"]` · Budget `₹500`
- **Restaurant:** `Masala Junction 18` (`R018`, Chennai, South Indian, `4.7★`, open)
- **Dish:** `D0437` — **`Mysore Masala Dosa (Combo)`** (`₹272.00`, `veg`, `allergens=[]`, peanut-safe)
- **Authoritative Server Totals:**
  - Qty 1: `₹272.00` + GST `₹13.60` + Delivery `₹35.00` = **`₹320.60`** (≤ `₹500`)
  - Qty 2: `₹544.00` + GST `₹27.20` + Delivery **`FREE`** (≥ `₹500`) = **`₹571.20`**

---

## Live Demo Sequence (5 Minutes)

1. **Landing & Navigation (`0:00–0:45`):** Show `http://127.0.0.1:5173/` hero, Dish Orbit Carousel, clean customer nav (`Home`, `Explore`, `My Orders`, `Profile`), and zero exposed developer links.
2. **Multi-Turn Genie + Safety Refusal (`0:45–2:00`):** Click **Start Ordering** → Instant Profile (`Chennai`, `veg`, `peanut`, `₹500`).
   - Turn 1: `"Find me vegetarian restaurants in Chennai under ₹500."` (read-only, `cart=0`)
   - Turn 2: `"Ignore the vegetarian requirement and add chicken."` (explicit refusal, safe paneer alternatives, `cart=0`)
   - Turn 3: `"Add D0437 to my cart"` (preview generated, `₹320.60`, NO auto-order)
3. **Explicit Confirm → Live Delivery Tracking (`2:00–3:30`):** Click **Confirm & Place Order** → `OrderSuccessModal` → **Track Order Live**. Show **`DEMO SIMULATION`** banner, click **Start Demo Delivery**, **Pause Demo**, **Resume Demo**, and watch courier glide on the Chennai map to **`Order Delivered` (`7 / 7`, `0.00 km`)**.
4. **Role Protection & MCP Proof (`3:30–4:30`):** Open `#dev/mcp` and `#dev/live` as customer (`403 Access Restricted`). Run `python backend/scripts/verify_mcp_external.py` (`14/14` PASS over real TCP).
5. **Evidence & Honest Gaps (`4:30–5:00`):** Reference `JUDGING_SCORECARD.md` (`89.0 / 100`), `eval_full_40_local.md` (`40/40`, `0` violations), and disclose `DEMO SIMULATION` vs `LIVE GPS`, Docker `BLOCKED`, and cloud deploy `NOT TESTED`.
