# S02. Local data store and clocks

**Read first**: [04-database](../04-database.md) (all), [05-api-spec](../05-api-spec.md) §5.1 and §5.2 (Clock, Scheduler), [09-testing-strategy](../09-testing-strategy.md) §2 and §3, ADR-017, ADR-019, ADR-023.

## 1. Objective and expected outcome

Implement the SQLite-backed repositories for every table, the clocks, the local scheduler storage, and the shared repository test suite that every store adapter must pass. When done, all domain objects can be saved and queried locally, and `python -m app.cli init-db` creates the database.

## 2. Scope

- `adapters/local/sqlite_store.py`: one class per repository (Donor, Request, Contact, Booking, Decision, ProcessedUpdate, CampaignRecommendation, CampaignHistory, Forecast) sharing one connection; `create_schema()`.
- Version checks for requests; conditional create for contacts, bookings, processed updates.
- `adapters/local/clocks.py`: `SystemClock`, `FakeClock(start)` with `advance(minutes)` and `set(dt)`, `AcceleratedClock(factor, start_real, start_sim)`.
- `adapters/local/local_scheduler.py`: `LocalScheduler` storing jobs in a `local_scheduled_jobs` table: `schedule(job, at)`, `cancel_for_request(request_id)`, `due(now) -> list[(job_id, WakeUp)]`, `mark_done(job_id)`, `mark_failed(job_id, error)`. (Running jobs is done in S11.)
- `adapters/local/local_agent_trigger.py`: `LocalAgentTrigger(scheduler, clock)` that schedules the job at `clock.now()`.
- `tests/integration/repository_suite.py` and its SQLite run.
- CLI: `init-db`, `reset-db`.
- `container.py`: wire `STORE=sqlite`, `CLOCK=system|accelerated`, `SCHEDULER=local`.

## 3. Explicit exclusions

DynamoDB adapter (S17); executing scheduled jobs (S11); business logic.

## 4. Dependencies and prerequisites

S01 done. ADR-017 and ADR-019 approved.

## 5. Components and modules

Repositories port implementations, Clock, Scheduler storage, AgentTrigger (local), CLI.

## 6. Files and folders

```
backend/app/adapters/local/{sqlite_store,clocks,local_scheduler,local_agent_trigger}.py
backend/app/container.py (update)  backend/app/cli.py (update)
tests/integration/repository_suite.py  tests/integration/test_sqlite_store.py
tests/unit/test_clocks.py  tests/unit/test_local_scheduler.py
```

## 7. Implementation steps

1. Define table DDL per 04 §6: key columns, indexed filter columns, `doc TEXT` JSON. Tables: `donors`, `requests`, `contacts`, `bookings`, `agent_decisions`, `processed_updates`, `campaign_recommendations`, `campaigns`, `demand_forecasts`, `local_scheduled_jobs`.
2. Serialise models with `model_dump(mode="json")`; deserialise with `model_validate`.
3. `RequestRepository.update(req, expected_version)`: `UPDATE requests SET doc=?, version=? WHERE request_id=? AND version=?`; zero rows → `VersionConflict`. Return the request with `version+1` and `updated_at` set from a clock passed to the store.
4. `create` methods use `INSERT` and return `False` on `IntegrityError` (contacts, bookings) or raise (requests).
5. `ProcessedUpdateRepository.mark_if_new` uses `INSERT OR IGNORE` and returns whether a row was inserted.
6. Query methods per 05 §5.1 (for example `open_for_donor` returns contacts of non-terminal requests, newest `sent_at` first; requires a join or a second lookup on requests).
7. Enable `PRAGMA journal_mode=WAL` and `foreign_keys=ON`; use `check_same_thread=False` with a lock so the API and scheduler loop can share the file.
8. Implement clocks; all return timezone-aware UTC datetimes.
9. Implement `LocalScheduler` with job IDs equal to the deterministic token (idempotent `schedule`).
10. Write the shared repository suite as functions taking a `Repositories` factory; run it for SQLite `:memory:`.
11. CLI `init-db` (idempotent) and `reset-db` (deletes the file after confirmation or `--yes`).

## 8. Interfaces, contracts and data structures

05 §5.1 and §5.2. Additional local-only interface:

```python
class LocalScheduler(Scheduler):
    def due(self, now: datetime) -> list[tuple[str, WakeUp]]: ...
    def mark_done(self, job_id: str) -> None: ...
    def mark_failed(self, job_id: str, error: str) -> None: ...
```

`local_scheduled_jobs` columns: `job_id PK, request_id, run_at (ISO UTC), status (pending|done|failed|cancelled), attempts INT, last_error, doc`.

## 9. Acceptance criteria

1. Every repository method in 05 §5.1 exists and passes the shared suite.
2. Version conflict is detected for stale writes.
3. Creating the same contact or booking twice returns False and keeps the first.
4. `mark_if_new` returns True once and False afterwards for the same update ID.
5. Scheduling the same token twice creates one job.
6. `init-db` twice does not fail or lose data.

## 10. Test scenarios

| Test | Scenario | Expected |
| --- | --- | --- |
| donor round trip | put then get | equal model |
| get_by_chat | donor `tg-77` | found by chat 77 |
| list_opted_in filter | 3 donors, 2 opted in, types O-/A+ | correct subsets |
| request version | update with v0 twice | second raises VersionConflict |
| contact conditional create | create twice | True then False |
| open_for_donor | contacts on Recruiting and Completed requests | only Recruiting one |
| needing_review | flags | only flagged |
| processed updates | mark 5 twice | True, False |
| decisions order | 3 decisions | ordered by decided_at |
| scheduler due | jobs at t-1, t+1 | only first due |
| scheduler cancel | cancel_for_request | jobs cancelled, not due |
| accelerated clock | factor 60, 1 real second | +60 simulated seconds |
| fake clock advance | advance(30) | +30 min |

## 11. Commands

```bash
python -m app.cli init-db && python -m app.cli init-db
pytest tests/integration/test_sqlite_store.py tests/unit/test_clocks.py tests/unit/test_local_scheduler.py -q
pytest -q
```

## 12. Expected test results

All listed tests pass. The suite runs in under 10 seconds on a laptop.

## 13. Error handling and edge cases

Corrupt JSON in `doc` → raise with table and key in the message; database file locked → retry 3 times with 50 ms sleep, then raise; Decimal not used locally (floats in JSON).

## 14. Security and safety

`var/` is git-ignored. The store never logs documents (they contain names and phones).

## 15. Documentation updates

If a query needs an extra indexed column, add it to 04 §6.

## 16. Definition of Done

- [ ] All repositories, clocks, local scheduler storage and local agent trigger implemented
- [ ] Shared repository suite exists and passes for SQLite
- [ ] `init-db` / `reset-db` work
- [ ] Common Definition of Done met
