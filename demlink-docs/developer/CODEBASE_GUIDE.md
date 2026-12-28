# Codebase guide

## The layout

```text
template.yaml            all AWS resources
scripts/                 package_lambda.py
.github/workflows/       tests and deployment
backend/
  config/                areas, centres, recruitment and campaign settings
  app/
    domain/              models, enums, errors. No logic, no imports from elsewhere
    ports/               interfaces: "something that can store donors"
    adapters/            local/, aws/, telegram/: the real implementations
    services/            the rules of the domain
    agent/               policy (decides), tools (acts), timing
    ml/                  features and scores in plain Python
    api/  bot/           the two entrances
    commands/  cli.py    the command line
    container.py         chooses the adapters
  learning/              training, evaluation, weekly job
  simulator/             invented donors and their behaviour
  notebooks/             two notebooks that explain the models
  tests/
dashboard/src/           pages/, components/, api.js, auth.js
demlink-docs/            docs/ (the design), developer/ (these pages)
```

## The one rule of the architecture

```mermaid
flowchart LR
  entrances[api, bot, cli] --> core[services, agent, ml, rules]
  core --> ports
  adapters --> ports
  container --> adapters
  entrances --> container
```

`services/`, `agent/`, `ml/` and `domain/` never import boto3, FastAPI, sqlite3, requests or an adapter. `tests/unit/test_architecture.py` fails if they do.

Services get everything through one object, `Deps`:

```python
def promote_standby(request_id: str, deps: Deps, ...) -> Contact | None:
    now = deps.clock.now()                               # never datetime.now()
    contacts = deps.repos.contacts.for_request(request_id)
```

A test passes a `Deps` with a fake clock and an in-memory database. AWS passes one with DynamoDB.

## Where is ...?

| I want to change ... | File |
| --- | --- |
| who may be contacted | `app/eligibility_rules.yaml` for the limits, `app/rules.py` for the rules |
| wave size, waiting times, exploration | `config/recruitment.yaml` |
| centres, time slots, areas | `config/centres.yaml`, `config/areas.yaml` |
| weights of the campaign rule score (comparison only) | `config/campaign_rules.yaml` |
| what the agent does | `app/agent/policy.py` |
| the texts of the bot | `app/bot/templates.py` |
| how typed replies are read | `app/services/interpretation.py` |
| who becomes primary or standby | `app/services/booking.py` |
| the sentences in the decision log | `app/services/explanations.py` |
| an API endpoint | `app/api/routes/`, `app/api/schemas.py` |
| a feature of the model | `app/ml/features.py`, then train again |
| how simulated donors behave | `simulator/config.yaml`, `simulator/behaviour.py` |
| a page of the dashboard | `dashboard/src/pages/` |

## The most important files

| File | What it holds |
| --- | --- |
| `app/rules.py` | `is_potential_donor`: all hard rules, each with a reason code |
| `app/services/ranking.py`, `waves.py` | Order the donors, choose the wave |
| `app/agent/policy.py` | `wake_up` and one function per step |
| `app/services/responses.py` | Every kind of donor answer |
| `app/services/booking.py` | The only place that creates or changes bookings |
| `app/services/decisions.py` | The decision log |
| `app/services/request_changes.py` | Safe updates of a request (version check, one retry) |
| `app/services/campaigns.py` | Campaign recommendations by the newest campaign model, and the staff decision |
| `app/adapters/aws/dynamodb_*.py` | The nine tables on AWS |
| `app/adapters/versioned_models.py` | Versions and rollback, for disk and S3 |
| `learning/job.py` | The weekly job, step by step |
| `simulator/history.py` | Creates the past that the models learn from |

## Recipes

**A new rule for donors:** add the limit to `eligibility_rules.yaml`, the check with a new reason code to `rules.py`, and tests just below, at and above the limit to `test_rules.py`.

**A new endpoint:** write the logic in a service, add a short route and a schema, test it in `tests/integration/`. The route itself should only translate.

**A new adapter:** implement the port, choose it in `container.py`, add the setting to `config.py` and `.env.example`.

**A new decision of the agent:** add it to `policy.py`, log it with `log_decision`, add a sentence to `explanations.py`.

## Habits in this code

- Time comes from `deps.clock`, is stored in UTC and shown in Addis Ababa time (`localtime.py`).
- Everything that can happen twice must be harmless the second time.
- Names, phone numbers and message texts never go into a log.
- Comments say why. The code says what.
