# DemLink

AI-assisted blood donor coordination system for Ethiopian blood banks.

DemLink helps blood banks respond faster to urgent shortages by registering donors through a Telegram bot, filtering strictly by eligibility rules, ranking potential donors with ML, recruiting in staged waves with a safety buffer, and recommending where to hold donation campaigns.

> **Important**: DemLink identifies **potential donors**, not medically approved donors. All screening, deferral, and acceptance decisions belong to blood bank staff. Only simulated donor data is used on the AWS Free plan.

---

## Main Features

- **Donor channel (Telegram bot)**: Guided English/Amharic registration with consent, Yes/No + time-slot replies, reconfirmation, and immediate `/stop` / `/start` opt-out control.
- **Urgent donor recruitment**: Rules-first filtering, ML show-up ranking, mixed recruitment waves (exploit + explore), safety buffer, standby promotion, and staff approval for urgent first waves.
- **Response interpretation**: Buttons-first UX; typed replies interpreted by an LLM into a validated schema with keyword fallback and staff review for unclear messages.
- **Donation location recommendation**: Weekly campaign recommendations comparing a rule-based baseline (`R`), show-up score sum (`M1`), and a Poisson turnout model (`M2`).
- **Continuous learning**: Weekly retraining of the show-up model, learned buffer calculation, and demand forecasting.
- **Staff dashboard**: React web interface for creating requests, approving waves, resolving unclear replies, recording outcomes, and reviewing recommendations and model metrics.

---

## Architecture

DemLink uses a **local-first, ports-and-adapters** architecture:

- **Core business logic** (`app/domain/`, `app/services/`, `app/agent/`, `app/rules.py`, `app/ml/predict.py`) is cloud-agnostic and depends only on interfaces in `app/ports/`.
- **Adapters** (`app/adapters/`) swap cleanly between local development (`sqlite3`, local scheduler, console/fake adapters, dev auth) and AWS (`DynamoDB`, `EventBridge Scheduler`, `Bedrock`, `S3`, `Cognito`, `Lambda`).
- **Deterministic agent (Level 1)**: Python policy orchestrates waves, buffers, and escalations; the LLM never decides eligibility, bookings, or status transitions.

---

## Technology Stack

| Area | Stack |
| --- | --- |
| Backend | Python 3.12, FastAPI, Mangum, Pydantic, PyYAML, Requests, PyJWT |
| Local storage & dev | SQLite (stdlib `sqlite3`), Uvicorn, HTTPX, Pytest |
| ML (training only) | Pandas, scikit-learn, Matplotlib (exported to JSON for pure-Python inference) |
| Frontend (planned, S13+) | React, Vite, AWS Amplify Auth |
| Cloud (planned, S17+) | AWS Lambda, Function URLs, DynamoDB, S3, CloudFront, Cognito, EventBridge Scheduler, Bedrock, SSM, CloudWatch, SAM, GitHub Actions |

---

## Repository Structure

```text
.
├── README.md                    # This overview
├── .gitignore
├── backend/
│   ├── .env.example             # Placeholder environment variables
│   ├── pytest.ini               # Pytest configuration and markers
│   ├── requirements.txt         # Runtime dependencies
│   ├── requirements-dev.txt     # Dev/test dependencies
│   ├── config/                  # YAML rules and placeholder areas/centres
│   ├── app/
│   │   ├── config.py            # Typed Settings loaded from env
│   │   ├── container.py         # Dependency wiring (only place importing adapters)
│   │   ├── cli.py               # Local dev & ML CLI
│   │   ├── domain/              # Enums, Pydantic models, domain errors
│   │   ├── ports/               # Protocol interfaces for core dependencies
│   │   ├── adapters/            # Local, Telegram, and AWS implementations
│   │   ├── services/            # Core business logic (S03+)
│   │   ├── agent/               # Agent policy and tools (S11+)
│   │   ├── ml/                  # Feature building and pure-Python inference (S07+)
│   │   ├── api/                 # Staff FastAPI endpoints (S06+)
│   │   └── bot/                 # Telegram webhook and router (S05+)
│   └── tests/
│       ├── unit/                # Fast offline unit & architecture tests
│       └── integration/         # Shared repository contract suite & SQLite tests
└── demlink-docs/                # Full technical documentation, ADRs, diagrams, slices
```

---

## Local Development Setup

Requires **Python 3.12**.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
```

Copy `backend/.env.example` to `backend/.env` if you want to override local defaults.

### Initialize or Reset the Database

```powershell
# Idempotent — safe to run repeatedly
python -m app.cli init-db

# Deletes and recreates the local SQLite database
python -m app.cli reset-db --yes
```

### Run Tests

```powershell
python -m pytest -q
```

Tests requiring real external services (Telegram, AWS, Bedrock) are marked `@pytest.mark.external` and skipped by default.

### Other CLI Commands

Run `python -m app.cli --help` to see all 14 commands. Commands belonging to upcoming slices print their target slice and exit with code `2`.

---

## Documentation

Detailed specifications live in [`demlink-docs/`](demlink-docs/README.md):

- [Agent & Contributor Rules](demlink-docs/AGENTS.md)
- [Overview & Requirements](demlink-docs/docs/01-overview-and-requirements.md)
- [System Architecture](demlink-docs/docs/02-architecture.md)
- [Database Design](demlink-docs/docs/04-database.md)
- [API Specification](demlink-docs/docs/05-api-spec.md)
- [AI/ML Architecture](demlink-docs/docs/06-ai-ml.md)
- [Agent Design](demlink-docs/docs/07-agent.md)
- [Implementation Roadmap](demlink-docs/docs/12-roadmap.md)
- [Open Questions & Design Issues](demlink-docs/docs/13-open-questions.md)
- [Implementation Slices (S01–S20)](demlink-docs/docs/slices/README.md)
- [Architecture Decision Records](demlink-docs/docs/adr/README.md)

---

## Contributing

1. Read [`demlink-docs/AGENTS.md`](demlink-docs/AGENTS.md) and the relevant slice spec before editing code.
2. Implement **one slice at a time**; keep changes scoped to the approved plan.
3. Keep core logic independent of cloud SDKs, web frameworks, and concrete adapters.
4. Keep modules small, cohesive, and single-responsibility with docstrings on public classes/functions.
5. Never commit `.env`, secrets, `.venv/`, local SQLite files, or real personal donor data.
6. Run `python -m pytest -q` and report real output before committing.
