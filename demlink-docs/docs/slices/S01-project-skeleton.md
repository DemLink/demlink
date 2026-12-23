# S01. Project skeleton, domain model and ports

**Read first**: [README](../../README.md), [AGENTS.md](../../AGENTS.md), [02-architecture](../02-architecture.md) §3 and §5, [04-database](../04-database.md) §3 and §4, [05-api-spec](../05-api-spec.md) §5, [10-local-development](../10-local-development.md) §3 to §4, ADR-016.

## 1. Objective and expected outcome

Create the repository structure, configuration loading, domain enums and models, domain errors, all port interfaces, the dependency container and an empty CLI. When done, `pytest -q` runs (with model and config tests) and every later slice has a place to put its code.

## 2. Scope

- Folder layout exactly as in 02 §3.1 (empty `__init__.py` files where needed).
- `requirements.txt` (runtime) and `requirements-dev.txt` (pytest, uvicorn, httpx).
- `app/config.py`: `Settings` loaded from environment variables with the defaults in `.env.example`.
- `app/domain/enums.py`: every enum in 04 §3.
- `app/domain/models.py`: Pydantic models for Donor, BloodRequest, Contact, Booking, AgentDecision, CampaignRecommendation, Campaign, DemandForecast, WakeUp, Interpretation, StaffUser, Button, SendResult, with field names and types from 04 §4.
- `app/domain/errors.py`: `DomainError`, `NotFound`, `InvalidState`, `VersionConflict`, `Unauthenticated`, `Forbidden`, `ValidationFailed`, `LLMError`, `ConfigError`.
- `app/ports/*.py`: Protocol classes exactly as in 05 §5.1 and §5.2 (including AgentTrigger, SecretProvider, Authenticator).
- `app/container.py`: `build_deps(settings) -> Deps`, selecting adapters by settings. Adapters not yet implemented raise `NotImplementedError("available from Sxx")` when chosen.
- `app/cli.py`: `python -m app.cli --help` lists commands; each command not yet implemented prints "not implemented yet (Sxx)" and exits with code 2.
- `.gitignore`, `.env.example`, `pytest.ini`, `backend/config/` with placeholder YAML files (`recruitment.yaml` with approved values, `areas.yaml` and `centres.yaml` with clearly marked placeholders).

## 3. Explicit exclusions

No adapters (S02 onwards), no business logic, no API routes, no bot, no dashboard, no AWS.

## 4. Dependencies and prerequisites

- None. Python 3.12 installed.
- Team approval of ADR-016 (ports and adapters) and OQ-01 (name; placeholder "DemLink" used if open).

## 5. Components and modules

Config, domain, ports, container, CLI.

## 6. Files and folders

```
.gitignore
backend/requirements.txt  backend/requirements-dev.txt  backend/pytest.ini  backend/.env.example
backend/config/recruitment.yaml  backend/config/areas.yaml  backend/config/centres.yaml
backend/app/__init__.py  backend/app/config.py  backend/app/container.py  backend/app/cli.py
backend/app/domain/{__init__,enums,models,errors}.py
backend/app/ports/{__init__,repositories,messenger,scheduler,llm,model_store,clock,auth,agent_trigger,secrets}.py
backend/app/{adapters/{local,telegram,aws},services,agent,ml,api,bot}/__init__.py
tests/unit/test_models.py  tests/unit/test_config.py  tests/unit/test_architecture.py
```

## 7. Implementation steps

1. Create folders and `__init__.py` files.
2. Write `requirements.txt`: `fastapi`, `mangum`, `pydantic`, `boto3`, `pyyaml`, `requests`, `pyjwt[crypto]`. Write `requirements-dev.txt`: `pytest`, `uvicorn`, `httpx`. Pin major versions as the team prefers (record them in the report).
3. Implement `Settings` (Pydantic `BaseModel` filled from `os.environ`; no extra dependency). Validate enum-like values (`STORE in {sqlite, dynamodb}` and so on). Raise `ConfigError` if `AUTH_MODE=dev` and `STAGE != local`.
4. Implement enums as `str, Enum` with values exactly as in 04 §3.
5. Implement models with defaults (for example `opted_in=False`, `intent="none"`, `role="none"`, `version=0`). Use `datetime` with timezone; validate `Button.data` length ≤ 64 bytes (UTF-8).
6. Implement ports as `typing.Protocol` with the exact signatures in 05.
7. Implement `Deps` dataclass and `build_deps` with adapter selection (raising `NotImplementedError` for missing ones).
8. Implement CLI with `argparse` subcommands: `init-db`, `reset-db`, `seed`, `seed-campaigns`, `add-test-donor`, `fake-donor`, `tick`, `run-scheduler`, `simulate-request`, `train-showup`, `train-campaign`, `learn`, `recommend`, `model-rollback`.
9. Write `.env.example` (10 §4), `.gitignore` (10 §9), `pytest.ini` (09 §1).
10. Write the tests.

## 8. Interfaces, contracts and data structures

As in 05 §5. Key model rules:

| Model | Rule |
| --- | --- |
| BloodRequest | `blood_type != "unknown"`; `units_needed` 1..20; `confirm_target >= units_needed` |
| Contact | composite identity `(request_id, donor_id)` |
| Booking | `booking_id == f"b-{request_id}-{donor_id}"` (validator) |
| WakeUp | `step` literal set; `token` non-empty |
| Button | `len(data.encode()) <= 64` |

## 9. Acceptance criteria

1. `pip install -r requirements.txt -r requirements-dev.txt` succeeds on Python 3.12.
2. `python -m app.cli --help` lists all 14 commands.
3. All enum values match 04 §3 exactly (tested).
4. Models reject invalid values listed in §8 (tested).
5. `Settings` refuses `AUTH_MODE=dev` with `STAGE=dev` (tested).
6. An architecture test fails if any file under `app/services`, `app/agent`, `app/rules.py`, `app/ml/predict.py` imports `boto3`, `requests`, `fastapi` or `app.adapters`.
7. `pytest -q` passes.

## 10. Test scenarios

| Test | Scenario | Expected |
| --- | --- | --- |
| test_enum_values | Compare enum values to a literal list from 04 | Equal |
| test_button_data_limit | 65-byte data | ValidationError |
| test_booking_id_format | wrong booking_id | ValidationError |
| test_request_unknown_type | blood_type unknown | ValidationError |
| test_settings_defaults | empty env | STORE=sqlite, LLM_PROVIDER=fake, AUTH_MODE=dev |
| test_settings_dev_auth_guard | STAGE=dev, AUTH_MODE=dev | ConfigError |
| test_architecture_imports | scan core files with `ast` | no forbidden imports (passes trivially now, protects later slices) |
| test_cli_help | run `python -m app.cli --help` via subprocess | exit 0, all commands listed |

## 11. Commands

```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python -m app.cli --help
pytest -q
```

## 12. Expected test results

All tests in `tests/unit/test_models.py`, `test_config.py`, `test_architecture.py` pass; no tests skipped except none expected.

## 13. Error handling and edge cases

- Unknown environment value → `ConfigError` with the variable name.
- Missing optional Telegram/AWS variables are allowed when the related adapter is not selected.

## 14. Security and safety

`.env` git-ignored; `.env.example` placeholders only; no secrets in defaults.

## 15. Documentation updates

Record pinned versions in [10-local-development](../10-local-development.md) §2 if pinned. Mark any deviation in the report.

## 16. Definition of Done

- [ ] Folder layout matches 02 §3.1
- [ ] Enums, models, errors, ports, Settings, Deps, CLI skeleton implemented
- [ ] Architecture import test present
- [ ] `pytest -q` passes (real output in report)
- [ ] Common Definition of Done met
