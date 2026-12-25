# Twiggy Genie — Updated Judging Scorecard (Post-Audit Sprint)

| Category | Max | Before | After | Delta | Evidence Backing Updated Score |
|---|---:|---:|---:|---:|---|
| Authentication & Data Model | 10 | 9.0 | **9.5** | +0.5 | Added `RevokedToken` table + `jti` claim + `POST /api/auth/logout`; verified immediate `401` on REST & `/mcp` even after cache reset (`test_jwt_logout_immediately_revokes_token_and_isolates_users`) + live Chrome `200` logout. Remaining: live PostgreSQL runtime untested locally. |
| Commerce API | 15 | 14.5 | **14.5** | 0.0 | All commerce, ETA, currency, price-tamper, and concurrency checks remain passing. Remaining: v1 dataset has no live kitchen stock counts. |
| MCP Server | 20 | 19.0 | **19.0** | 0.0 | `14/14` official MCP Python SDK checks over real TCP; revoked tokens now rejected on `/mcp`. Remaining: public deployed URL untested. |
| Agent Quality | 20 | 16.5 | **17.5** | +1.0 | Added `75s` turn deadline, explicit `empty_response` error handling, non-dict arg guard, single-round duplicate mutating call blocking, and `retry_count`/`rounds_completed` telemetry; `40/40` local eval passes. Remaining: full 40-intent live Gemini eval pending upstream stability. |
| Safety & Guardrails | 15 | 14.0 | **14.5** | +0.5 | Added spoof-resistant sliding-window rate limiter (`429` + `Retry-After`) keying on verified JWT `sub` / real client IP; `9/9` + `19/19` adversarial tests pass. Remaining: v1 dataset lacks full ingredient lists. |
| Evaluation | 10 | 8.5 | **8.5** | 0.0 | `eval_full_40_post_sprint.json/.md` (`40/40`, `0` violations, strict Bucket A/B/C separation). Remaining: full 40-intent live Gemini report pending upstream API. |
| Engineering | 10 | 7.5 | **8.5** | +1.0 | `97/97` pytest with **`0` warnings**, global safe `500` JSON handler, Dockerfile `HEALTHCHECK`, `0` Explore a11y hints, `ProfileModal` `role="dialog"` + `Escape`, mobile `ON WAY` label, `5/5` viewports zero overflow, `0` npm vulnerabilities. Remaining: Docker build `BLOCKED`, cloud deploy `NOT TESTED`, real device GPS `NOT TESTED`. |
| **TOTAL** | **100** | **89.0** | **92.0** | **+3.0** | **Strictly evidence-backed; no unverified external points claimed** |

> Reaching `95+` requires executing the **blocked/external** checks outside this Windows machine: building the Docker image & deploying to Neon PostgreSQL + Hugging Face Spaces + Vercel, completing a stable 40-intent live LLM evaluation, and verifying real physical courier device GPS.
