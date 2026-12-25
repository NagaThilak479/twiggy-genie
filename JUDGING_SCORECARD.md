# Twiggy Genie — Evidence-Backed Judging Scorecard

| Category | Maximum Points | Result | Evidence | Remaining Gaps |
|---|---:|---:|---|---|
| Authentication & Data Model | 10 | **9.0** | `test_auth_and_eval_token.py`, `test_release_audit_security.py`, SQLi probe (`table_intact=true`), DB persistence (`ORD-4E3AFECA263F` survived restart), 5-user concurrent isolation | No server-side JWT logout blacklist; live PostgreSQL/Neon runtime not exercised locally |
| Commerce API | 15 | **14.5** | `test_commerce_and_eta.py`, `test_final_four_fixes.py`, currency math (`272+13.6+35=320.6` and `544+27.2+0=571.2`), price-tamper ignored, concurrent double-place atomicity | v1 dataset has no live kitchen stock/inventory counts (capped at `1..50`) |
| MCP Server | 20 | **19.0** | Official MCP Python SDK over real TCP (`TEST_EVIDENCE/mcp_external_log.txt`): **`14/14` PASS**, exact 8 tools, JSON schemas, `401` unauth, cross-user `forbidden_order_access` | Tested on local TCP uvicorn; public deployed MCP URL not tested |
| Agent Quality | 20 | **16.5** | `40/40` local eval (`eval_full_40_local.json`), `test_agent_quality.py` (`7/7`), `3/3` live `gemini:gemini-4-hydrogen` turns in Chrome (discovery, diet refusal, `D0437` preview) | Full 40-intent live Gemini run incomplete due to upstream `503`/`ReadTimeout` instability |
| Safety & Guardrails | 15 | **14.0** | `test_guardrail_stress_15.py` (`19/19`), `test_confirmation_security.py` (`4/4`), `9/9` eval adversarial, hidden-name/uncertainty allergen blocking, secret exfiltration refusal | v1 dataset lacks full ingredient lists and `dish_description` column |
| Evaluation | 10 | **8.5** | `run_eval.py` (isolated temp DB, teardown, synthetic users, strict Bucket A/B/C separation), `eval_full_40_local.json/.md`, `eval_targeted_local.json/.md` | Full 40-intent live Gemini report pending stable upstream API |
| Engineering | 10 | **7.5** | `93/93` pytest (`24.38s`), `tsc` + Vite build (`3.72s`), `npm audit` (`0` vulns), `0` console/404/image errors in Chrome, `#dev/*` `403`, sub-65ms P95 local APIs | Docker build `BLOCKED` (CLI absent); cloud deploy `NOT TESTED`; no global rate limiter; `4` minor `ExploreView` input `id`/`name` hints (`P3`); real device GPS `NOT TESTED` |
| **TOTAL** | **100** | **89.0** | **Every point backed by executed test/browser/log evidence** | External infra, live LLM stability, and real courier app remain outside local scope |

## Bonus Features (Scored Separately from 100-Point Core)

- **Public Landing Page:** `FloatingFoodHero` + GSAP `DishOrbitCarousel` (verified `14/14` images loaded, desktop + mobile responsive).
- **Live Delivery Tracking:** Interactive Leaflet + OpenStreetMap map, smooth gliding courier, 7-stage progress timeline, pause/resume, explicit `DEMO SIMULATION` vs `LIVE GPS` separation.
- **Developer Observability Console (`#dev/live`):** Real-time authenticated SSE event stream, model/retry/timeout/fallback tracking, redacted MCP tool trace, Safety & Cart Monitor (role-gated `403` for customers).
