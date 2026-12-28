# Test plan: Anthropic with a real key: scan planner and assistant (not run)

**Status: plan only.** Run it only after the owner approves the spend and provides an Anthropic API key. Expected
cost is under US$0.25 for the whole plan with the caps below. Every planner call is pre-reserved against the run's
AI budget, and a call is refused when the worst case could exceed it
(`test_ai_planner_makes_no_call_when_budget_cannot_cover_worst_case`).

## Prerequisites (owner)
- Put the key in a file readable only by the service (`chmod 600`) and point `ANTHROPIC_API_KEY_FILE` at it, or
  set `ANTHROPIC_API_KEY` in a private environment.
- Never put it in the repository, the chat, the preview container (its start script removes it) or the CI.
- Settings for the test:

  | Setting | Value |
  |---|---|
  | `SITEVERIQ_AI_PROVIDER` | `anthropic` |
  | `SITEVERIQ_AI_MODEL` | the default from `config.py`, or a cheaper listed model |
  | `SITEVERIQ_AI_EFFORT` | `low` |
  | `SITEVERIQ_MAX_AI_COST_CAP_USD` | `0.05` |
  | `SITEVERIQ_ALLOWED_PRIVATE_TARGETS` | the demo shop's host:port only |

## Steps and expected results
| # | Step | Expected |
|---|---|---|
| 1 | Settings → AI provider → "Check connection (free)" | Calls the Models API only (no tokens billed); shows the model as available; the key never appears in the page, the response or the logs |
| 2 | Run against the demo shop with AI budget US$0.02 | The planner chooses only from the in-scope candidates; usage shows real input and output tokens and a cost of US$0.02 or less; the 8 seeded defects are still found |
| 3 | Run with AI budget US$0.0001 | No AI call is made (the worst case cannot be covered); the deterministic planner finishes the run |
| 4 | Two runs at once in one organization whose remaining AI budget covers only one | The second is refused or falls back; the organization never exceeds its budget (matches `test_org_wide_ai_budget_is_reserved_across_concurrent_runs`) |
| 5 | Revoke the key, then check the connection | Shows "The API key was rejected (401)." and starts no planner calls |
| 6 | Assistant: choose the Anthropic model in Settings, set `SITEVERIQ_ASSISTANT_DAILY_USD=0.10`, and ask about the scan until the cap is reached | Answers name only findings of that scan and are labelled with the model. After the cap, the built-in answer is used and labelled as such, also after a restart |
| 7 | Compare the dashboard spend with IronEye's metered cost | IronEye's figure is equal or higher; it never under-counts (cache reads are metered at the full input price) |

Record per run the tokens, the metered cost, the provider's reported cost, the steps, and the defects found.
Attach the run reports. Real external sites stay out of scope unless the owner consents and the domain is verified.
