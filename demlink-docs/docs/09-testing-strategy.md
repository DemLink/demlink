# 09. Testing and evaluation strategy

## 1. Test levels

| Level | Folder | What | Tools | Runs in CI | External services |
| --- | --- | --- | --- | --- | --- |
| Unit | `tests/unit/` | One function or class: rules, waves, ranking, interpretation validation, predict, campaign scoring, state transitions | pytest | Yes | None (fakes) |
| Integration (local) | `tests/integration/` | Several services with the SQLite store and fakes: registration flow, request lifecycle, API endpoints via FastAPI TestClient | pytest, httpx | Yes | None |
| Contract | `tests/integration/test_contracts.py` | API responses match 05; repository adapters pass the same shared test suite | pytest | Yes | None for SQLite; DynamoDB adapter tests marked `aws` |
| External | `tests/external/` | Real Telegram dev bot, real Bedrock, real DynamoDB | pytest marker `external` / `aws` | No (manual) | Yes |
| End-to-end (local) | `tests/e2e/` | Simulated request from creation to Completed using the fake donor driver and an accelerated clock | pytest | Yes | None |
| Manual | `docs/` checklists | Bot on a phone, dashboard screens, demo rehearsal | Checklist | No | Telegram, browser |
| Evaluation | `learning/evaluate.py` | Model vs baseline, mixed vs pure waves, R vs M1 vs M2 | Python | No | None |

`pytest.ini`:

```ini
[pytest]
testpaths = tests
markers =
    external: needs real Telegram or Bedrock (not run by default)
    aws: needs real AWS resources (not run by default)
addopts = -m "not external and not aws"
```

## 2. Fakes and fixtures

| Fake | Location | Behaviour |
| --- | --- | --- |
| `RecordingMessenger` | `tests/fakes/messenger.py` | Stores every sent message and its buttons; can simulate failure or `blocked` |
| `FakeClock` | `adapters/local/clocks.py` | Settable time; `advance(minutes)` |
| `FakeLLM` | `adapters/local/fake_llm.py` | Keyword rules; or scripted responses (including invalid JSON) for tests |
| `InMemoryScheduler` | `tests/fakes/scheduler.py` | Records jobs; `run_due(clock)` executes due ones |
| `SqliteStore(":memory:")` | adapter | Fresh database per test |
| `FakeDonorDriver` | `tests/fakes/donor_driver.py` | Builds Telegram update dicts (button taps, texts, contacts) for the router |
| Fixtures | `tests/fixtures/` | `donors_small.json` (10 donors with known eligibility), `areas_test.yaml`, `centres_test.yaml`, `showup_model_test.json` |

Rules for fixtures: simulated data only; dates relative to a fixed `FakeClock` time (`2026-12-22T08:00:00Z`).

## 3. Shared repository test suite

`tests/integration/repository_suite.py` defines tests every repository adapter must pass (create, conditional create, version conflict, queries). It is run against `SqliteStore` always, and against `DynamoDbStore` with the `aws` marker. This guarantees that the local and AWS stores behave the same.

## 4. Required test coverage by area

| Area | Must test |
| --- | --- |
| Rules | Each rule pass and fail, boundaries (age 18 and 65, exactly 90 days, cooldown 7 days), reason codes, unknown blood type |
| Buffer | 4 urgent → 8; 4 normal → 6; 1 normal → 2; learned buffer clamp and minimum data rule |
| Waves | Score sum stop rule; min 5; max 40; exploration share and rounding; share 0 gives pure ranking; effective missing with and without pending |
| Ranking | Deterministic order; baseline without model; pure-Python score equals scikit-learn (training test) |
| Registration | Every step; invalid date; contact from another user rejected; STOP; START after STOP; resume halfway |
| Responses | Yes / slot / No; late answers; duplicates; changed answers; stale callbacks; typed reply paths |
| Interpretation | Valid JSON; invalid JSON; extra keys; wrong enum; low confidence; LLM exception; keyword fallback both / neither |
| Agent | Propose without sending; approval gate; wave → wait → book; escalation; widening; no candidates; deadline passed; duplicate wake-ups; reconfirm; promote standby; error back-off |
| API | Each endpoint: success, 401, 403, 404, 409, validation |
| Campaigns | Normalisation (including equal values → 0.5); weights sum; ranking; the newest M2 always ranks, also a weaker one; no model → 409 and no ranking by R; accept and reject; explanation text |
| Learning | Show-up model replaced only if not worse; campaign model always replaced; metrics saved; forecast formula |

## 5. Evaluation metrics (approved list)

| Metric | How | Target for the demo |
| --- | --- | --- |
| Donors per 10 messages (model vs baseline) | Top-10 test on held-out requests | Model clearly higher |
| Time to fill a request | 100 simulated requests: created → Booked (simulated minutes) | Faster than baseline policy |
| Fill rate | Share of simulated requests reaching `units_needed` donations | Above 90% |
| Messages per donation | Total messages ÷ donations | Lower than baseline |
| Classifier accuracy | At least 40 labelled typed replies (English, Amharic Latin script, Amharic Ethiopic, mixed) | Above 85% |
| Campaign accuracy | Expected vs actual donors in simulated campaigns (MAE); top-1 hit rate R vs M2 | Within about 20%; M2 ≥ R. A goal, not a condition for using M2 |

Additional [PROPOSED]: explore vs exploit donation rates (to show exploration cost), share of requests escalated.

## 6. Evaluation procedure

1. `python -m simulator.simulate --donors 1000 --requests 300 --seed 42` (writes history and CSV).
2. Train the show-up model; record AUC and top-10 metrics.
3. `python -m learning.evaluate --requests 100 --seed 7 --policy baseline` and `--policy model`.
4. Generate campaigns, train M2, compare R, M1, M2.
5. Produce the comparison table and charts for the report (`var/reports/`).

## 7. Commands

```bash
cd backend
pytest -q                               # unit + integration + e2e (no external)
pytest tests/unit -q
pytest -m external -q                   # manual, needs .env with a dev bot / Bedrock
pytest -m aws -q                        # manual, needs AWS credentials and a dev stack
```

## 8. Manual test checklists

- Bot: new phone registers, answers Yes / No, picks a slot, reconfirms, STOP, START.
- Dashboard: sign in, create request, approve, watch progress, resolve unclear, record outcomes, view campaigns, view model page.
- Demo: the 10-minute script from the PDF guide (kept in [12-roadmap.md §5](12-roadmap.md)).

## 9. Reporting rule

Test results in reports and pull requests must be copied from real runs. Never write that tests passed without running them.
