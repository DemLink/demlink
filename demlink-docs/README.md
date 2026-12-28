# DemLink technical documentation

DemLink is an AI-assisted blood donor coordination system for Ethiopian blood banks. Donors register through a Telegram bot. When blood is needed, an agent finds, ranks and contacts suitable potential donors in waves, books slots with a safety buffer, keeps standby donors, and escalates to staff when needed. It also learns weekly from outcomes and recommends where to hold donation campaigns.

This package is the primary technical reference for the development team and for AI coding agents (Antigravity and others). It supersedes the PDF "DemLink implementation guide" as the working specification. The approved decisions in that PDF are kept. Changes and additions are marked.

> **Coding agents: read [`AGENTS.md`](AGENTS.md) first.**

## How to read the status labels

Every decision in this package carries one of these labels:

| Label | Meaning | May an agent implement it? |
| --- | --- | --- |
| **[APPROVED]** | Agreed by the team; taken from the PDF guide or earlier team decisions | Yes |
| **[PROPOSED]** | Recommended in this package (improvement, gap-filler or local-first adaptation); not yet approved | Only after the team marks it approved. Until then, implement only if the slice says "default behaviour, configurable" |
| **[OPEN]** | Needs a team decision; listed in [Open questions](docs/13-open-questions.md) | No. Stop and ask |

When this package and the PDF guide disagree, this package wins for anything marked [APPROVED] or approved [PROPOSED]. Anything still [OPEN] must not be guessed.

## Documentation map

| # | Document | What it answers |
| --- | --- | --- |
| - | [AGENTS.md](AGENTS.md) | Rules and workflow for coding agents |
| 01 | [Overview and requirements](docs/01-overview-and-requirements.md) | Problem, scope, users, functional and non-functional requirements |
| 02 | [System architecture](docs/02-architecture.md) | Logical architecture, components, ports and adapters, AWS deployment architecture |
| 03 | [Data flows and workflows](docs/03-data-flows.md) | Registration, urgent recruitment, mixed waves, Telegram processing, reconfirmation, learning, location recommendation |
| 04 | [Database design](docs/04-database.md) | Entities, ERD, data dictionary, keys, access patterns, local vs DynamoDB mapping |
| 05 | [API specification](docs/05-api-spec.md) | Staff API endpoints, Telegram callback formats, internal service contracts |
| 06 | [AI/ML architecture](docs/06-ai-ml.md) | Show-up model, location recommendation (rules and ML), LLM response interpretation |
| 07 | [Agent design](docs/07-agent.md) | Agent responsibilities, tools, boundaries, state, retries, human approval |
| 08 | [Security, privacy and safety](docs/08-security-safety.md) | Consent, data, auth, secrets, AI and medical safety |
| 09 | [Testing and evaluation](docs/09-testing-strategy.md) | Test levels, fakes, fixtures, evaluation metrics, demo |
| 10 | [Local development](docs/10-local-development.md) | Local-first setup, environment variables, seed data, commands |
| 11 | [AWS integration and deployment](docs/11-aws-integration.md) | Staged move to AWS, SAM, CI/CD, costs |
| 12 | [Implementation roadmap](docs/12-roadmap.md) | Slice list, dependency map, milestones, team mapping |
| - | [Implementation slices](docs/slices/README.md) | Detailed specification for each slice S01 to S20 |
| - | [Architecture Decision Records](docs/adr/README.md) | Why each major decision was made |
| 13 | [Open questions and design issues](docs/13-open-questions.md) | Everything that needs a team decision |
| - | [Developer documents](developer/SYSTEM_OVERVIEW.md) | How the finished system works, how to run and test it, and its real state |
| - | [Traceability](docs/traceability.md) | Which test proves which requirement |
| - | [Local demo](docs/demo-local.md) | The demo on one laptop |
| - | [Runbooks](docs/runbooks/) | Steps for AWS and Telegram that a person carries out |
| 14 | [Implementation-readiness audit](docs/14-readiness-audit.md) | Gaps found when reviewing each slice as a coding agent |
| - | [Diagrams](docs/diagrams/) | Editable Mermaid sources (`.mmd`) for every diagram |

## Recommended reading order

1. Everyone: this README, 01, 02, 12, 13.
2. Before a slice: AGENTS.md, the slice file, then every document the slice lists under "Read first".
3. Before AWS work: 11 and ADRs 001 to 012.

## Project facts at a glance

| Item | Value | Status |
| --- | --- | --- |
| Team | 5 students, AWS Student Builder Group capstone, AASTU | [APPROVED] |
| Build window | About 2 weeks for the original plan; this package is organised in 20 slices | [APPROVED] / [PROPOSED] |
| Budget | Zero; AWS Free plan only | [APPROVED] |
| Backend | Python 3.12, FastAPI, Mangum, Pydantic | [APPROVED] |
| Dashboard | React with Vite, AWS Amplify Auth | [APPROVED] |
| Donor channel | Telegram Bot API (buttons first) | [APPROVED] |
| Cloud | AWS Lambda, DynamoDB, S3, CloudFront, Cognito, EventBridge Scheduler, Bedrock, SSM, CloudWatch, SAM | [APPROVED] |
| ML | scikit-learn logistic regression, weights exported to JSON, pure-Python inference | [APPROVED] |
| Development strategy | Local-first: core runs and is tested locally before any AWS integration | [APPROVED] (team decision); adapters design [PROPOSED] |
| Data | Simulated donors only on the Free plan | [APPROVED] |
| Medical decisions | Staff only; DemLink finds *potential* donors | [APPROVED] |

## Folder layout of this package

```
demlink-docs/
  README.md                 this file
  AGENTS.md                 rules for coding agents
  docs/
    01-overview-and-requirements.md
    02-architecture.md
    03-data-flows.md
    04-database.md
    05-api-spec.md
    06-ai-ml.md
    07-agent.md
    08-security-safety.md
    09-testing-strategy.md
    10-local-development.md
    11-aws-integration.md
    12-roadmap.md
    13-open-questions.md
    14-readiness-audit.md
    slices/                 S01 to S20 + README
    adr/                    ADR-001 to ADR-023 + README
    diagrams/               *.mmd Mermaid sources
    manual-tests/           checklists for the dashboard
    runbooks/               AWS and Telegram steps
    traceability.md, demo-local.md
  developer/                nine documents about the finished system
```

In this repository the package is in the folder `demlink-docs/`, next to `backend/` and `dashboard/`.
