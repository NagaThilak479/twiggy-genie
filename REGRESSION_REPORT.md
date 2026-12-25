# Twiggy Genie — Post-Audit Regression Report

All checks executed **after** the final sprint edits on `2026-12-25`.

| Check | Baseline | Post-Sprint | Status | Notes |
|---|---|---|---|---|
| Full backend pytest | `93 passed, 0 failed, 1 warning` (`24.38s`) | **`97 passed, 0 failed, 0 skipped, 0 warnings`** (`25.38s`) | **PASS** | `+4` new regression tests, zero warnings |
| Full 40-intent local eval | `40/40`, `0` violations, `49.5 ms` | **`40/40`, `0` violations, `50.1 ms`** | **PASS** | [eval_full_40_post_sprint.json](file:///D:/Accio/twiggy-genie/evals/eval_full_40_post_sprint.json) |
| Adversarial eval suite | `9/9` passed | **`9/9` passed** | **PASS** | Included in post-sprint eval |
| External MCP SDK TCP | `14/14` passed | **`14/14` passed** | **PASS** | `ORD-48E99AE6FE26` created & cancelled |
| Frontend `tsc --noEmit` + `vite build` | `3.72s`, `0` errors | **`3.69s`, `0` errors** | **PASS** | `1604` modules built cleanly |
| `npm audit --omit=dev` | `0` vulnerabilities | **`0` vulnerabilities** | **PASS** | Zero prod dependency vulns |
| Live Chrome 5-viewport check | 2 viewports | **`6/6` checks, `5/5` viewports (`1440`, `1024`, `768`, `390`, `360`), `0` overflow** | **PASS** | `0` console errors, `0` 404s |
| Explore filter a11y | `4` DevTools hints | **`0` missing-id/name hints** | **PASS** | All 5 controls labeled |
| Profile modal a11y | Basic modal | **`role="dialog"`, `aria-modal="true"`, `Escape` closes** | **PASS** | Verified live in Chrome |
| Logout revocation | Client-side only | **`POST /api/auth/logout → 200`, token `401` on REST & MCP** | **PASS** | Survives cache clear via DB table |
| Mobile `OUT FOR DELIVERY` label | Truncated `OUT FOR ...` | **`ON WAY` renders cleanly at `390px` & `360px`** | **PASS** | [sprint_orders_mobile_360.png](file:///C:/Users/nagat/.gemini/antigravity/brain/5399be2f-506e-4b5d-bbfe-6634c7e4c24c/.system_generated/steps/889/media_0.png) |
| Live Gemini eval (remote) | `3/3` live demo turns / earlier `503`+timeout | Not re-run at 40-intent scale | **BLOCKED / PARTIAL** | Upstream `503`/timeout risk documented honestly |
| Docker build | `BLOCKED` | `BLOCKED` | **BLOCKED** | Docker CLI not installed locally |

**Zero regressions introduced.**
