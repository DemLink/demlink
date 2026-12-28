# DemLink

AI-assisted blood donor coordination system for Ethiopian blood banks.

DemLink helps blood banks respond faster to urgent shortages by registering donors through a Telegram bot, filtering strictly by eligibility rules, ranking potential donors with ML, recruiting in staged waves with a safety buffer, and recommending where to hold donation campaigns.

> **Important**: DemLink identifies **potential donors**, not medically approved donors. All screening, deferral, and acceptance decisions belong to blood bank staff. Only simulated donor data is used on the AWS Free plan.

---

## Main Features

- **Donor channel (Telegram bot)**: Guided registration with consent (English; Amharic texts are still to be written), Yes/No + time-slot replies, reconfirmation, and immediate `/stop` / `/start` opt-out control.
- **Urgent donor recruitment**: Rules-first filtering, ML show-up ranking, mixed recruitment waves (exploit + explore), safety buffer, standby promotion, and staff approval for urgent first waves.
- **Response interpretation**: Buttons-first UX; typed replies interpreted by an LLM into a validated schema with keyword fallback and staff review for unclear messages.
- **Donation location recommendation**: Weekly campaign recommendations by a trained Poisson turnout model (`M2`), which staff accept or reject. A rule-based score (`R`) and the show-up score sum (`M1`) serve as comparison only.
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

Python 3.12, FastAPI, Pydantic and SQLite in the backend. React 18 and Vite in the dashboard. scikit-learn for training only. AWS Lambda, DynamoDB, EventBridge Scheduler, Cognito, S3, CloudFront and Bedrock in the cloud, described in one SAM template. Reasons: [TECH_STACK](demlink-docs/developer/TECH_STACK.md).

---

## Status

The complete system runs and is tested locally. The AWS part is written and tested offline, but **not deployed yet**. Details, evidence and known limits: [IMPLEMENTATION_STATUS](demlink-docs/developer/IMPLEMENTATION_STATUS.md).

---

## Quick Start

Needs Python 3.12 and Node.js 20.19 or newer. Windows PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt -r learning/requirements.txt
python -m pytest -q

python -m app.cli init-db
python -m app.cli seed --donors 2000 --requests 200 --seed 42
python -m app.cli train-showup
python -m app.cli simulate-request --blood-type A+ --units 4 --urgency urgent --auto-approve
```

The last command plays a whole request with simulated donors. How to start the API, the agent, the dashboard and the bot: [SETUP_AND_RUN](demlink-docs/developer/SETUP_AND_RUN.md). A guided tour: [demo on one laptop](demlink-docs/docs/demo-local.md).

---

## Repository Structure

```text
backend/        API, bot, agent, services, simulator, model training, tests
dashboard/      React dashboard for staff
demlink-docs/   design documents, decisions, developer documents
template.yaml   all AWS resources
scripts/        packaging for AWS Lambda
.github/        tests and deployment
```

---

## Documentation

| For | Read |
| --- | --- |
| Understanding the system | [Overview](demlink-docs/developer/SYSTEM_OVERVIEW.md), [workflow](demlink-docs/developer/SYSTEM_WORKFLOW.md), [data flow](demlink-docs/developer/DATA_FLOW.md), [AI and ML](demlink-docs/developer/AI_ML_GUIDE.md) |
| Working on the code | [Codebase guide](demlink-docs/developer/CODEBASE_GUIDE.md), [testing](demlink-docs/developer/TESTING_GUIDE.md), [rules for contributors](demlink-docs/AGENTS.md) |
| The design and its reasons | [Design documents](demlink-docs/README.md), [decisions](demlink-docs/docs/adr/README.md), [open questions](demlink-docs/docs/13-open-questions.md) |

---

## Contributing

1. Read [`demlink-docs/AGENTS.md`](demlink-docs/AGENTS.md) and the relevant slice spec before editing code.
2. Implement **one slice at a time**; keep changes scoped to the approved plan.
3. Keep core logic independent of cloud SDKs, web frameworks, and concrete adapters.
4. Keep modules small, cohesive, and single-responsibility with docstrings on public classes/functions.
5. Never commit `.env`, secrets, `.venv/`, local SQLite files, or real personal donor data.
6. Run `python -m pytest -q` and report real output before committing. Update [IMPLEMENTATION_STATUS](demlink-docs/developer/IMPLEMENTATION_STATUS.md) when the state changes.
