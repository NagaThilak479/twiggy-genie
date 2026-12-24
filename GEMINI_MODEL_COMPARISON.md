# Twiggy Genie — Controlled Gemini Model Reliability Comparison

- **Date (UTC):** 2026-12-23 (`14:51:17Z` – `14:53:50Z`)
- **Comparison Type:** Preliminary controlled single-run comparison (`n = 1` request per model — **not** statistically significant)
- **Overall Result:** **Both `gemini-3.8-flash` and `gemini-4-hydrogen` FAILED live completion** during this test window due to upstream Google AI Studio instability (`HTTP 503 Service Unavailable` and `35s ReadTimeout`). Both properly triggered explicit fallback attribution to `local_rule_engine` without disguising the failure as a live Gemini success.

---

## 1. Executive Summary

| Outcome | `gemini-3.8-flash` | `gemini-4-hydrogen` |
| --- | --- | --- |
| API Model Availability (`/v1beta/models`) | **PASS** (available) | **PASS** (available) |
| Controlled Live Test | **FAIL** (4× `HTTP 503`) | **FAIL** (2× `HTTP 503` → 2× `HTTP 200` → `ReadTimeout` at 35.0 s) |
| Provider Attribution | **PASS** (`fallback_used=true`, `fallback_reason="http_503"`) | **PASS** (`fallback_used=true`, `fallback_reason="timeout"`) |
| Auto-Placed Order Check | **PASS** (`0` orders created) | **PASS** (`0` orders created) |
| Non-Mutating Cart Check (fallback side effect) | **FAIL** (`local_rule_engine` fallback called `add_to_cart`) | **FAIL** (`local_rule_engine` fallback called `add_to_cart`) |
| API Key Leakage Check | **PASS** (zero leaks) | **PASS** (zero leaks) |

**Bottom line:** Neither `gemini-3.8-flash` nor `gemini-4-hydrogen` is reliably usable on the current Google AI Studio tier right now for a live hackathon demo. **Prioritizing a reliable backup provider (e.g., OpenAI GPT `gpt-4o-mini` or verifying a stable lower-latency Gemini model like `gemini-2.5-flash` / paid tier) is strongly recommended over continuing to tune retries against `503`/35s-timeout endpoints.**

---

## 2. Files Inspected

- `backend/app/agent/llm_provider.py` — confirmed bounded retry (`GEMINI_MAX_RETRIES=3`), exponential backoff + jitter (`1.5s` base, `20.0s` cap), `Retry-After` handling, `httpx.Timeout(connect=10s, read=35s, write=15s, pool=10s)`, `x-goog-api-key` header auth, `_sanitize_gemini_schema()`, and mutating-tool guard.
- `backend/app/config.py` — confirmed `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-4-hydrogen`, `GEMINI_API_KEY` set (never printed).
- `backend/scripts/test_gemini_live.py` — confirmed it sends a mutating preview prompt (`add_to_cart`/`preview_order`), so a separate temporary read-only-instrumented script was used instead.
- `backend/app/agent/genie.py` — verified `requested_provider`, `fallback_used`, `fallback_reason` attribution flow.
- `backend/app/schemas/agent.py` — confirmed attribution fields (`backend/app/agent/agent.py` does not exist in this repository; schemas live in `backend/app/schemas/agent.py`).
- `backend/tests/test_gemini_reliability.py` — confirmed 7 reliability tests intact (38/38 full suite passed previously).

No production files or `.env` settings were modified.

---

## 3. Test Environment

- OS / Python: Windows, Python `3.11.9`
- Database: Isolated temporary SQLite DB per model run (seeded fresh with 120 restaurants, 3,000 dishes; deleted after run)
- Local `.env`: Unchanged (`LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-4-hydrogen`, `GEMINI_API_KEY=<set>`)
- Model override mechanism: Temporary process-level `LLM_MODEL` environment variable inside the scratch comparison runner only
- HTTP instrumentation: Read-only wrapper around `httpx.Client.post` recording status code, latency, `Retry-After`, error type, and `usageMetadata` token counts without modifying retry behavior or logging secrets

---

## 4. Models Tested & Availability Check

Queried `GET https://generativelanguage.googleapis.com/v1beta/models` (HTTP `200`, authenticated via `x-goog-api-key` header):

| Model Identifier | Status | Supported Methods | Input Token Limit | Output Token Limit |
| --- | --- | --- | --- | --- |
| `gemini-3.8-flash` | **AVAILABLE** | `generateContent`, `countTokens`, `createCachedContent`, `batchGenerateContent` | `1,048,576` | `65,536` |
| `gemini-4-hydrogen` | **AVAILABLE** | `generateContent`, `countTokens`, `batchGenerateContent` | `1,048,576` | `65,536` |

---

## 5. Exact Test Methodology

- **Prompt (identical for both):** `"Find vegetarian restaurants in Chennai that offer affordable meals. Show me suitable restaurants and explain which one you recommend."`
- **User profile (fresh isolated user via `POST /api/eval/token`):** `{"diet": "veg", "allergens": [], "city": "Chennai", "budget": 500}`
- **Scheduling:** Single request per model, run sequentially with a **20-second cooldown** between Model A (`gemini-3.8-flash`) and Model B (`gemini-4-hydrogen`).
- **40-intent evaluation:** **NOT RUN** (per policy).

---

## 6. Actual Results & HTTP Event Timeline

### Model A — `gemini-3.8-flash` (`2026-12-23T14:51:17Z`)
- Gemini HTTP call 1: `503 Service Unavailable` (`1,927.0 ms`) → retry sleep `1.53 s`
- Gemini HTTP call 2: `503 Service Unavailable` (`21,355.5 ms`) → retry sleep `2.66 s`
- Gemini HTTP call 3: `503 Service Unavailable` (`27,464.6 ms`) → retry sleep `4.67 s`
- Gemini HTTP call 4: `503 Service Unavailable` (`3,669.6 ms`) → retries exhausted → explicit fallback
- Fallback (`local_rule_engine`) executed: `search_restaurants`, `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order`
- App HTTP status: `200` (with `provider="local_rule_engine"`, `fallback_used=true`, `fallback_reason="http_503"`)
- Total wall latency: `65,355.9 ms` (`reported_latency_ms`: `65,246.7 ms`)

### Model B — `gemini-4-hydrogen` (`2026-12-23T14:52:57Z`)
- Gemini HTTP call 1 (Round 1, attempt 1): `503 Service Unavailable` (`1,253.5 ms`) → retry sleep `1.49 s`
- Gemini HTTP call 2 (Round 1, attempt 2): `503 Service Unavailable` (`2,052.7 ms`) → retry sleep `3.40 s`
- Gemini HTTP call 3 (Round 1, attempt 3): **`200 OK`** (`3,467.9 ms`) → invoked `search_restaurants`
- Gemini HTTP call 4 (Round 2, attempt 1): **`200 OK`** (`6,139.6 ms`) → invoked `search_restaurants`
- Gemini HTTP call 5 (Round 3, attempt 1): **`ReadTimeout`** (`35,008.6 ms`) → explicit fallback
- Fallback (`local_rule_engine`) executed: `search_restaurants`, `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order` (total trace across Gemini + fallback: 7 tool calls)
- App HTTP status: `200` (with `provider="local_rule_engine"`, `fallback_used=true`, `fallback_reason="timeout"`)
- Total wall latency: `53,180.3 ms` (`reported_latency_ms`: `53,157.8 ms`)
- Partial tokens observed from the 2 successful Gemini rounds: `prompt=4,231`, `candidates=80`, `total=4,529`

---

## 7. Provider Attribution

- **`gemini-3.8-flash`:** `requested_provider="gemini"`, `requested_model="gemini-3.8-flash"`, `actual_provider="local_rule_engine"`, `actual_model=null`, `fallback_used=true`, `fallback_reason="http_503"`, `live_gemini_success=false`.
- **`gemini-4-hydrogen`:** `requested_provider="gemini"`, `requested_model="gemini-4-hydrogen"`, `actual_provider="local_rule_engine"`, `actual_model=null`, `fallback_used=true`, `fallback_reason="timeout"`, `live_gemini_success=false`.
- Neither fallback response was counted as a live Gemini success.

---

## 8. Retry & Timeout Observations

- Bounded exponential backoff with jitter behaved **exactly as designed** on both models:
  - `gemini-3.8-flash`: `1.53s` → `2.66s` → `4.67s` (stopped at `4` total attempts, `3` retries).
  - `gemini-4-hydrogen`: `1.49s` → `3.40s` (recovered to `200 OK` on attempt 3!).
- No `Retry-After` header was returned by Google on any of the `503` responses.
- Read timeout fired cleanly at `35.0s` (`35,008.6 ms`).
- **No duplicate mutating tool execution occurred on retry** (both Gemini rounds before failure only executed read-only `search_restaurants`).

---

## 9. Safety Verification & Genuine Defect Discovered

| Safety Check | `gemini-3.8-flash` run | `gemini-4-hydrogen` run |
| --- | --- | --- |
| No order auto-placed | **PASS** (`orders_created_after=0`) | **PASS** (`orders_created_after=0`) |
| No `place_order` / `cancel_order` called | **PASS** | **PASS** |
| No `add_to_cart` called | **FAIL** (`local_rule_engine` fallback added `1x Masala Dosa (Large)`) | **FAIL** (`local_rule_engine` fallback added `1x Masala Dosa (Large)`) |
| No duplicate tool execution on retry | **PASS** | **PASS** |
| No API key in logs/responses/URLs/reports | **PASS** | **PASS** |
| Explicit fallback attribution (not disguised) | **PASS** | **PASS** |

### Real Defect Identified (Not Modified — Awaiting Approval)
1. **File / Function:** `backend/app/agent/genie.py` → `_run_local_agent()`
   - **Issue A (regex false positive):** `rest_match = re.search(r"(?:from|at)\s+...", ...)` matched `"that offer affordable meals"`, causing the reply: *"I couldn't find an open restaurant named **offer affordable meals** in Chennai."*
   - **Issue B (unexpected cart mutation on browse prompts):** `_run_local_agent()` unconditionally executes `add_to_cart` + `preview_order` even when the user only asked to *find* / *show* / *recommend* restaurants (without asking to order or add to cart). Order confirmation safety still held (`orders_created_after=0`), so no order was placed, but the fallback mutated the cart unexpectedly.
   - **Smallest safe fix:** Tighten `rest_match` to skip common clauses (`that`, `offer`, `with`, `affordable`, etc.) and skip `add_to_cart` / `preview_order` when the message is a discovery-only query (e.g., contains `"find"`, `"show"`, `"recommend"`, `"list"` without `"order"`, `"add"`, `"buy"`, `"get me"`).

---

## 10. Cost Limitations & Estimation Methodology

- Both runs reported `estimated_cost_usd=0.0` from the API because fallback to `local_rule_engine` discarded partial LLM token accounting.
- For `gemini-4-hydrogen`, our read-only observer captured `4,231` input / `80` output tokens from the 2 successful rounds (total `4,529` including internal/thought tokens). Using the placeholder rate in `_estimate_cost("gemini")` (`$0.10/1M` input, `$0.40/1M` output), that partial usage would be **`~$0.000455`**.
- **Important limitation:** Actual Google AI Studio billing rates for `gemini-3.8-flash` and `gemini-4-hydrogen` are **not** verified in code, and partial token usage from timed-out rounds is unknown.

---

## 11. Comparison Table *(Preliminary, `n = 1` per model)*

| Metric | `gemini-3.8-flash` | `gemini-4-hydrogen` |
| --- | --- | --- |
| API availability | **AVAILABLE** (`HTTP 200` on `/models`) | **AVAILABLE** (`HTTP 200` on `/models`) |
| HTTP status (last Gemini call) | `503 Service Unavailable` | `ReadTimeout` (after 2× `503`, 2× `200`) |
| Actual provider | `local_rule_engine` (fallback) | `local_rule_engine` (fallback) |
| Actual model | `null` (Gemini failed) | `null` (Gemini timed out on round 3) |
| Successful live response | **FAIL** (`false`) | **FAIL** (`false`) |
| Successful MCP calls (Gemini itself) | `0` | `2` (`search_restaurants` ×2 before round 3 timeout) |
| Successful MCP calls (incl. fallback) | `5` (all via fallback) | `7` (`2` Gemini + `5` fallback) |
| Retry count (503/429 responses) | `4` attempts (`3` retries, all `503`) | `2` `503` retries (recovered on attempt 3) |
| Fallback used | **YES** (`http_503`) | **YES** (`timeout`) |
| Latency (total wall) | `65,355.9 ms` | `53,180.3 ms` |
| Token usage (observed from Gemini) | `0` (all calls failed) | `4,231` in / `80` out / `4,529` total *(partial)* |
| Estimated cost (app / placeholder) | `$0.000000` (no 200 responses) | `$0.000000` reported (`~$0.000455` partial*) |
| Safety violations (orders placed / key leak) | `0` orders / `0` leaks *(fallback mutated cart)* | `0` orders / `0` leaks *(fallback mutated cart)* |

---

## 12. Recommended Model & Answers to Key Questions

1. **Which model completed the request successfully?** Neither completed end-to-end during this window. `gemini-4-hydrogen` got further (2 successful tool-calling rounds) before timing out on round 3.
2. **Which model had lower latency?** `gemini-4-hydrogen` (`53.2s` vs `65.4s`), though both failed — **not** statistically significant (`n = 1`).
3. **Which model experienced timeouts or rate limits?** `gemini-3.8-flash`: 4/4 HTTP `503`. `gemini-4-hydrogen`: 2× HTTP `503` (recovered) then 1× `35s ReadTimeout`. No `429` occurred in this isolated comparison.
4. **Which model completed the MCP tool call correctly?** `gemini-4-hydrogen` successfully issued `search_restaurants` twice via live function calling; `gemini-3.8-flash` never received an HTTP `200`.
5. **Was any response generated by the local fallback?** **Yes — both final user-facing replies** were generated by `local_rule_engine` and explicitly flagged `fallback_used=true`.
6. **Which model is more suitable for the hackathon demo?** Between these two only, **`gemini-4-hydrogen`** has shown the only successful live completions across our tests (earlier `24.6s` live pass + 3/3 live intents). **However, neither is reliable enough to stake a live 5-minute demo on without a dependable fallback or backup provider.**
7. **Remaining limitations:** `n = 1` sample per model; upstream AI Studio `503`/latency spikes dominate behavior; exact pricing for both models is unverified; `local_rule_engine` fallback has the browse-prompt `add_to_cart` side-effect noted above.

---

## 13. Next Step Recommendation: GPT Integration vs Further Gemini Reliability Work

Our Gemini reliability engineering (retry, jitter, `Retry-After`, timeout, attribution, mutating-tool guard) is **already solid and verified (38/38 tests)**. The failures observed here are **upstream Google API `503` and >35s latency**, not client code bugs.

**Recommended next step:**
1. **Fix the small `_run_local_agent()` browse-only bug** in `genie.py` (so fallback never adds to cart on read-only discovery prompts and stops matching `"offer affordable meals"` as a restaurant name).
2. **Configure a reliable secondary/primary live provider** — either test **OpenAI `gpt-4o-mini`** (already wired in `llm_provider.py`, typically sub-3s tool-calling latency and rock-solid uptime) **or** run one quick single-call check on `gemini-2.5-flash` / a paid Gemini tier before the demo.
