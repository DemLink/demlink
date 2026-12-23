# AGENTS.md: rules for coding agents working on DemLink

This file is for Antigravity and any other AI coding agent. Human developers follow it too. It applies to every task in this repository.

## 1. Before you touch code

1. Read `README.md` (status labels and documentation map).
2. Read the slice file you were asked to implement (`docs/slices/Sxx-*.md`), completely.
3. Read every document listed in that slice under **Read first**.
4. Check `docs/13-open-questions.md`. If your slice depends on an item marked **[OPEN]** that is not yet answered, stop and report it. Do not guess.
5. Confirm that all slices listed under **Dependencies** are marked done in `docs/12-roadmap.md` (Slice status table). If not, stop and report.

## 2. The workflow (always in this order)

1. **Analyse**: restate the slice objective, scope and exclusions in your own words. List the files you expect to create or change.
2. **Propose a plan**: numbered steps, files, functions and tests. List assumptions and any deviation from the docs.
3. **Wait for approval**: do not write code until a human approves the plan. Small clarifications are fine.
4. **Implement**: only the approved scope.
5. **Test**: write the tests listed in the slice and run them. Run the full unit suite too.
6. **Review yourself**: walk the slice's Acceptance criteria and Definition of Done, one by one.
7. **Report**: use the completion report template in section 8.

## 3. Scope rules

- Implement only the requested slice. Do not start the next slice.
- Do not make unrelated changes (no drive-by refactors, renames or formatting of untouched files).
- Do not change public interfaces (ports, API contracts, database fields, enum values, callback formats) unless the slice says so. If a change is needed, stop and ask.
- Do not implement anything marked **[OPEN]**. Implement **[PROPOSED]** items only when the slice explicitly includes them, and keep them configurable as the slice describes.
- Significant architectural changes (new component, new storage, new external service, changing ports, moving logic between layers) require approval first.

## 4. Approved technology stack

Use only these unless a slice or an approved ADR adds something.

| Area | Approved |
| --- | --- |
| Language | Python 3.12 (backend, ML, simulator); JavaScript with React for the dashboard |
| Backend libraries | fastapi, mangum, pydantic, boto3, pyyaml, requests, pyjwt[crypto] |
| Dev and test (Python) | pytest, uvicorn (local server), httpx (needed by FastAPI's TestClient) |
| ML (training only) | pandas, scikit-learn, matplotlib (notebooks and learning job, never inside the request path) |
| Dashboard | react, vite, aws-amplify, @aws-amplify/ui-react, react-router-dom |
| Local persistence | Python standard library `sqlite3` ([PROPOSED] ADR-017) |
| AWS | Lambda, Function URLs, DynamoDB, S3, CloudFront, Cognito, EventBridge Scheduler, Bedrock (Converse API), SSM Parameter Store, CloudWatch, AWS SAM |
| CI/CD | GitHub Actions |

**Do not add any other dependency** (no ORMs, no Celery, no LangChain or agent frameworks, no python-telegram-bot, no Redux, no CSS frameworks, no test coverage plugins) without approval. If you believe one is needed, explain why in your plan.

## 5. Architecture rules (must never be broken)

1. **Core business logic is cloud-agnostic.** Code in `backend/app/services/`, `backend/app/agent/`, `backend/app/rules.py` and `backend/app/ml/predict.py` must not import `boto3`, `requests`, FastAPI or any adapter. It talks only to the ports in `backend/app/ports/`.
2. **Adapters live in `backend/app/adapters/`** (local, telegram, aws). Wiring happens only in `backend/app/container.py`.
3. **Rules first, model second, staff last.** Eligibility and compatibility rules always filter before any ranking. No model or LLM output can make an ineligible donor eligible.
4. **The LLM never decides.** It only interprets typed text into a validated structure, and writes wording. It never decides eligibility, never creates or cancels bookings, never changes request status, and never sends messages on its own.
5. **Bookings and status changes are deterministic.** They are created only by `services/booking.py` and `services/recruitment.py` after validated input.
6. **Every agent action is logged** as an AgentDecision with a reason.
7. **Every external input is idempotent.** Telegram updates are de-duplicated by `update_id`. Agent wake-ups are safe to repeat.
8. **Time comes from the Clock port**, never from `datetime.now()` directly in core code.
9. **Configuration numbers live in YAML or environment variables**, never hard-coded (ages, intervals, buffers, wave sizes, waits, weights).

## 6. Coding conventions

- Python: PEP 8, type hints on all public functions, Pydantic models for data crossing boundaries, f-strings, no wildcard imports.
- Names: modules `snake_case.py`; classes `PascalCase`; functions and variables `snake_case`; constants `UPPER_SNAKE`.
- Enum values exactly as in `docs/04-database.md` (for example `no_show`, `AwaitingApproval`).
- Times: store ISO 8601 strings with timezone (`2026-12-22T09:00:00+03:00` or UTC `Z`). Compute in UTC; display in Africa/Addis_Ababa.
- Money and medical values are never stored. Weight and last donation are bands.
- Logging: use the standard `logging` module; include `request_id` (and `donor_id` where relevant) in every log line. Never log phone numbers, tokens or full names.
- Errors: raise domain exceptions from `backend/app/domain/errors.py`; the API layer maps them to HTTP codes as listed in `docs/05-api-spec.md`.
- Dashboard: functional React components, one page per file in `dashboard/src/pages/`, API calls only through `dashboard/src/api.js`.

## 7. Testing rules

- Write the unit and integration tests listed in the slice. Use the fakes in `backend/app/adapters/local/` and `tests/fakes/`; never call real Telegram, AWS or Bedrock in unit tests.
- Run the tests and paste the real command and the real summary line from the output in your report.
- **Never claim a test passed unless you actually ran it in this session.** If you could not run a test, say so and why.
- Do not delete, skip or weaken existing tests to make them pass. If a test is wrong, report it.
- Tests that need real external services are marked `@pytest.mark.external` and are not run by default.

## 8. Completion report template

```
Slice: Sxx - <name>
Status: Done / Partially done / Blocked
Files created: ...
Files changed: ...
Tests added: ...
Commands run and results (copied from real output):
  $ pytest tests/unit -q
  <summary line>
Acceptance criteria: each one with met / not met and how verified
Assumptions made: ...
Deviations from the docs (with reason): ...
Open questions / blockers: ...
Documentation updated: ...
```

## 9. Documentation rules

- If your implementation changes behaviour, an interface, a field, a command or a configuration value, update the relevant document in `docs/` in the same change and list it in your report.
- Mark the slice as done in the Slice status table in `docs/12-roadmap.md` only after a human accepts it.
- Never edit an ADR's decision; propose a new ADR that supersedes it.

## 10. Secrets and safety

- Never write, print, log or commit credentials, bot tokens, AWS keys, Cognito secrets or webhook secrets. Use environment variables locally (`.env`, which is git-ignored) and SSM Parameter Store on AWS.
- `.env.example` contains placeholder values only.
- Use simulated donor data only. Never add real personal data to fixtures, seeds or logs.
- Do not deploy to AWS, create AWS resources, or change the Telegram webhook unless the slice explicitly says so and a human has approved it. Deployments can cost money.
- Never weaken a safety rule (eligibility, consent, opt-out, staff approval) to make a test or demo work.

## 11. When you are unsure

Stop and ask. A short question costs less than a wrong implementation. Good reasons to stop:

- The slice and another document disagree.
- An [OPEN] item affects your work.
- You need a new dependency, table, field, endpoint or port.
- A test you did not write fails.
