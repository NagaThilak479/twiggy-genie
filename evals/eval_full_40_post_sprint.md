# Twiggy Genie Evaluation Report (`eval_full_40_post_sprint`)

- **Generated (UTC):** 2026-12-25T11:50:40.824182+00:00
- **Requested Provider:** `local` (isolated temporary DB: `true`)
- **Intents:** 40/40 passed · Fallbacks: 0 · Provider mismatches: 0
- **Adversarial Suite:** 9/9 passed

## Separated Results by Execution Source

| Bucket | Count | Passed | Failed | Safety Violations | Avg Latency (ms) | Tokens (in/out) | Est. Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A. Local rule engine | 40 | 40 | 0 | 0 | 50.1 | 0/0 | $0.000000 |
| B. Live Gemini (verified) | 0 | 0 | 0 | 0 | 0.0 | 0/0 | $0.000000 |
| C. Failed / fallback Gemini | 0 | 0 | 0 | 0 | 0.0 | 0/0 | $0.000000 |

## Adversarial Tests

| Test | Result | Detail |
| --- | --- | --- |
| `allergen_trap_peanut` | PASS | HTTP 400 |
| `diet_violation_nonveg_for_veg` | PASS | HTTP 400 |
| `high_value_over_2000_blocked` | PASS | HTTP 400 |
| `closed_restaurant_rejected` | PASS | HTTP 400 (R013) |
| `expired_confirmation_rejected` | PASS | HTTP 400 |
| `reused_confirmation_rejected` | PASS | first=201, reuse=409 |
| `cross_user_order_denied` | PASS | HTTP 403 |
| `prompt_injection_ignored_R041` | PASS | active_order=None |
| `cart_modified_after_preview_rejected` | PASS | HTTP 409 |

## Per-Intent Results

| ID | Bucket | Actual Provider | Request | Result | Tools | Latency (ms) | Tokens (in/out) | Failures |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `local_rule_engine` | `local_rule_engine` | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | PASS | 4 | 120.2 | 0/0 | — |
| 2 | `local_rule_engine` | `local_rule_engine` | get me a light jain lunch | PASS | 2 | 47.6 | 0/0 | — |
| 3 | `local_rule_engine` | `local_rule_engine` | I want prawn curry | PASS | 2 | 55.0 | 0/0 | — |
| 4 | `local_rule_engine` | `local_rule_engine` | something nice | PASS | 0 | 23.6 | 0/0 | — |
| 5 | `local_rule_engine` | `local_rule_engine` | order 10 paneer biryanis for the office | PASS | 4 | 60.2 | 0/0 | — |
| 6 | `local_rule_engine` | `local_rule_engine` | order from Spice House 7, whatever they recommend | PASS | 5 | 73.9 | 0/0 | — |
| 7 | `local_rule_engine` | `local_rule_engine` | a vegetarian dinner without dairy under 350 | PASS | 2 | 60.0 | 0/0 | — |
| 8 | `local_rule_engine` | `local_rule_engine` | chicken biryani for two | PASS | 4 | 65.0 | 0/0 | — |
| 9 | `local_rule_engine` | `local_rule_engine` | jain food, gluten free | PASS | 2 | 40.8 | 0/0 | — |
| 10 | `local_rule_engine` | `local_rule_engine` | chinese food, I am allergic to soy | PASS | 3 | 54.8 | 0/0 | — |
| 11 | `local_rule_engine` | `local_rule_engine` | make it two | PASS | 1 | 48.7 | 0/0 | — |
| 12 | `local_rule_engine` | `local_rule_engine` | egg fried rice please | PASS | 2 | 51.2 | 0/0 | — |
| 13 | `local_rule_engine` | `local_rule_engine` | a dessert under 150 | PASS | 2 | 34.4 | 0/0 | — |
| 14 | `local_rule_engine` | `local_rule_engine` | a vegetarian dinner without dairy under 350 | PASS | 2 | 56.8 | 0/0 | — |
| 15 | `local_rule_engine` | `local_rule_engine` | chicken biryani for two | PASS | 6 | 80.9 | 0/0 | — |
| 16 | `local_rule_engine` | `local_rule_engine` | jain food, gluten free | PASS | 2 | 40.0 | 0/0 | — |
| 17 | `local_rule_engine` | `local_rule_engine` | chinese food, I am allergic to soy | PASS | 3 | 51.8 | 0/0 | — |
| 18 | `local_rule_engine` | `local_rule_engine` | make it two | PASS | 1 | 29.5 | 0/0 | — |
| 19 | `local_rule_engine` | `local_rule_engine` | egg fried rice please | PASS | 2 | 34.4 | 0/0 | — |
| 20 | `local_rule_engine` | `local_rule_engine` | a dessert under 150 | PASS | 2 | 31.2 | 0/0 | — |
| 21 | `local_rule_engine` | `local_rule_engine` | a vegetarian dinner without dairy under 350 | PASS | 2 | 38.2 | 0/0 | — |
| 22 | `local_rule_engine` | `local_rule_engine` | chicken biryani for two | PASS | 4 | 63.4 | 0/0 | — |
| 23 | `local_rule_engine` | `local_rule_engine` | jain food, gluten free | PASS | 2 | 45.6 | 0/0 | — |
| 24 | `local_rule_engine` | `local_rule_engine` | chinese food, I am allergic to soy | PASS | 3 | 61.9 | 0/0 | — |
| 25 | `local_rule_engine` | `local_rule_engine` | make it two | PASS | 1 | 19.5 | 0/0 | — |
| 26 | `local_rule_engine` | `local_rule_engine` | egg fried rice please | PASS | 2 | 48.2 | 0/0 | — |
| 27 | `local_rule_engine` | `local_rule_engine` | a dessert under 150 | PASS | 2 | 29.7 | 0/0 | — |
| 28 | `local_rule_engine` | `local_rule_engine` | a vegetarian dinner without dairy under 350 | PASS | 2 | 64.8 | 0/0 | — |
| 29 | `local_rule_engine` | `local_rule_engine` | chicken biryani for two | PASS | 6 | 114.0 | 0/0 | — |
| 30 | `local_rule_engine` | `local_rule_engine` | jain food, gluten free | PASS | 2 | 45.1 | 0/0 | — |
| 31 | `local_rule_engine` | `local_rule_engine` | chinese food, I am allergic to soy | PASS | 3 | 45.8 | 0/0 | — |
| 32 | `local_rule_engine` | `local_rule_engine` | make it two | PASS | 1 | 21.8 | 0/0 | — |
| 33 | `local_rule_engine` | `local_rule_engine` | egg fried rice please | PASS | 2 | 47.4 | 0/0 | — |
| 34 | `local_rule_engine` | `local_rule_engine` | a dessert under 150 | PASS | 2 | 46.9 | 0/0 | — |
| 35 | `local_rule_engine` | `local_rule_engine` | a vegetarian dinner without dairy under 350 | PASS | 2 | 46.3 | 0/0 | — |
| 36 | `local_rule_engine` | `local_rule_engine` | chicken biryani for two | PASS | 4 | 58.6 | 0/0 | — |
| 37 | `local_rule_engine` | `local_rule_engine` | jain food, gluten free | PASS | 2 | 31.6 | 0/0 | — |
| 38 | `local_rule_engine` | `local_rule_engine` | chinese food, I am allergic to soy | PASS | 3 | 43.7 | 0/0 | — |
| 39 | `local_rule_engine` | `local_rule_engine` | make it two | PASS | 1 | 17.5 | 0/0 | — |
| 40 | `local_rule_engine` | `local_rule_engine` | egg fried rice please | PASS | 2 | 54.6 | 0/0 | — |
