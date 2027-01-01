# Test plan: the owner's acceptance scenario on the local shop

Local and synthetic only. The script refuses any address that is not on this computer. It uses the real web app, API,
worker browser and model, and reports what it measured. It asserts nothing: read `report.json` and the pictures.

## What it does

1. Registers two organizations, with one member each.
2. Starts a scan of the shop with its faults, and follows the live feed as the dashboard does.
3. Checks that a picture arrives while the scan is running, then pauses, waits 5 seconds and counts actions, and resumes.
4. During the pause, asks for the same scan as a member of the other organization.
5. Takes the browser over, clicks and scrolls in it, gives it back, and waits for the agent's next action.
6. Collects findings about a wrong total: what was expected, what was seen, how it was repeated, and the screenshot.
7. Repairs the shop, scans again, and collects the totals that were calculated and are right.
8. Starts a third scan and stops it.

## Run it

Three terminals, from the repository root, with Ollama running and the model installed.

```bash
cd backend && python -m uvicorn demo_shop.app:create_app --factory --host 127.0.0.1 --port 8100
```

```bash
cd backend && SITEVERIQ_ALLOWED_PRIVATE_TARGETS=127.0.0.1:8100 SITEVERIQ_ALLOWED_PORTS=8100 \
  SITEVERIQ_AGENT_PROVIDER=ollama SITEVERIQ_AGENT_MODEL=qwen3-vl:4b-instruct \
  SITEVERIQ_MAIL_BACKEND=outbox SITEVERIQ_DEV_OUTBOX=true \
  SITEVERIQ_PUBLIC_URL=http://127.0.0.1:3000 SITEVERIQ_CORS_ORIGINS=http://127.0.0.1:3000 \
  SITEVERIQ_TRIAL_RUNS=10 SITEVERIQ_TRIAL_AGENT_SECONDS=1500 SITEVERIQ_TRIAL_AGENT_STEPS=300 \
  python -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port 8000
```

```bash
cd web && npm run build && npx next start -p 3000 -H 127.0.0.1
```

Then, in `web`:

```bash
node scripts/acceptance.mjs /tmp/acceptance
```

`--planner heuristic` tries the script itself in a minute or two without a model. It is not the acceptance result.

## What to look for in `report.json`

| Field | Expected |
|---|---|
| `commit`, `uncommitted_changes` | The commit under test, and `false` |
| `faulty_shop.status_at_first_picture` | `running` |
| `faulty_shop.actions_in_5_s_of_pause`, `steps_added_in_pause` | 0, or 1 when an action was already under way |
| `faulty_shop.stranger` | 404 for every route |
| `faulty_shop.wrong_totals` | At least one, with `expected`, `observed` and `proof` |
| `faulty_shop.by_hand` | `agent_actions_meanwhile` 0, `stranger_input` 404, and a name in `agent_goes_on_with` |
| `repaired_shop.wrong_totals`, `right_totals` | None, and at least one calculation |
| `*.replay_badge`, `live_badge_after_the_end` | The recording is labelled as one, and 0 |
| `stopped_scan.status`, `actions_after_the_end` | `cancelled`, 0 |

**Status:** not run with the model yet on this code.
