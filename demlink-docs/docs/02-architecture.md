# 02. System architecture

This document separates the **logical application architecture** (what the parts are and how they talk, independent of where they run) from the **AWS deployment architecture** (where each part runs in the cloud). Thanks to the ports-and-adapters design, the same logical architecture runs locally and on AWS.

## 1. Architectural principles

| # | Principle | Status |
| --- | --- | --- |
| P1 | Serverless and event-driven on AWS: code runs only on a Telegram update, a staff request or a timer | [APPROVED] |
| P2 | One backend code base; each entry point is a different handler | [APPROVED] |
| P3 | Rules first, model second, staff last | [APPROVED] |
| P4 | Buttons first, LLM second | [APPROVED] |
| P5 | Local-first: all core logic runs and is tested locally; AWS is added in stages | [APPROVED] (team decision) |
| P6 | Ports and adapters: core logic depends on interfaces; local and AWS implementations are swappable | [PROPOSED] (ADR-016); required to satisfy P5 |
| P7 | Human in the loop for urgent first waves, unclear replies and all medical outcomes | [APPROVED] |

## 2. High-level logical architecture

```mermaid
flowchart LR
  Donor([Donor<br/>Telegram app]) <-->|messages, buttons| BOT[Telegram channel<br/>bot router]
  Staff([Blood bank / hospital staff]) <-->|browser| DASH[Staff dashboard<br/>React]
  DASH -->|HTTPS JSON + token| API[Staff API<br/>FastAPI]
  BOT --> CORE
  API --> CORE
  subgraph CORE[DemLink core - business logic]
    RULES[Eligibility and<br/>compatibility rules]
    REC[Recruitment engine<br/>waves, buffer, standby]
    AGENT[Agent orchestrator<br/>tools + policy]
    ML[Show-up model<br/>and campaign model]
    CAMP[Location<br/>recommendation]
    INTERP[Response<br/>interpretation]
  end
  CORE --> STORE[(Data store)]
  CORE --> SCHED[Scheduler<br/>wake-ups, weekly job]
  SCHED --> AGENT
  INTERP --> LLM[LLM service]
  AGENT -->|send messages| BOT
  LEARN[Learning job<br/>weekly batch] --> STORE
  LEARN --> MS[(Model store)]
  ML --> MS
```

*Source: [`diagrams/01-high-level-architecture.mmd`](diagrams/01-high-level-architecture.mmd)*

### Layers

| Layer | Contains | Kind of logic |
| --- | --- | --- |
| Channels | Telegram bot router, staff dashboard | Presentation and input parsing |
| Entry points | Bot webhook (FastAPI), local polling runner, Staff API (FastAPI), agent handler, CLI | Thin: parse, authenticate, call services |
| Core services | Registration, responses, rules, compatibility, ranking, waves, recruitment, booking, interpretation, explanations, campaigns, forecasting | Business logic (deterministic), calls to ML and LLM through ports |
| Agent | Policy and tools | Deterministic orchestration |
| ML | Feature building, show-up prediction, campaign prediction | Traditional ML inference (pure Python) |
| Ports | Repositories, Messenger, Scheduler, LLMClient, ModelStore, Clock | Interfaces only |
| Adapters | Local (SQLite, console messenger, local scheduler, fake LLM, file model store, fake clock), Telegram, AWS (DynamoDB, EventBridge Scheduler, Bedrock, S3) | Infrastructure-specific |
| Offline | Simulator, training scripts, learning job | Batch / ML training |

## 3. Component-level architecture

```mermaid
flowchart TB
  subgraph Entry[Entry points]
    WH[bot/webhook.py<br/>FastAPI app]
    POLL[adapters/telegram/polling.py<br/>local only]
    APIM[api/main.py<br/>FastAPI app]
    RUN[agent/run.py<br/>wake_up handler]
    CLI[cli.py<br/>seed, tick, train, simulate]
  end
  subgraph Services[services - pure business logic]
    ROUTER[bot/router.py]
    REG[services/registration.py]
    RESP[services/responses.py]
    INT[services/interpretation.py]
    RULES[rules.py + compatibility.py]
    RANK[services/ranking.py]
    WAVES[services/waves.py]
    RECR[services/recruitment.py]
    BOOK[services/booking.py]
    CAMP[services/campaigns.py]
    FC[services/forecasting.py]
    EXPL[services/explanations.py]
  end
  subgraph Agent[agent]
    POL[agent/policy.py]
    TOOLS[agent/tools.py]
  end
  subgraph ML[ml]
    FEAT[ml/features.py]
    PRED[ml/predict.py]
    CM[ml/campaign_model.py]
  end
  subgraph Ports[ports - interfaces]
    PREPO[Repositories]
    PMSG[Messenger]
    PSCH[Scheduler]
    PLLM[LLMClient]
    PMS[ModelStore]
    PCLK[Clock]
  end
  POLL --> WH
  WH --> ROUTER
  ROUTER --> REG
  ROUTER --> RESP
  RESP --> INT
  APIM --> RECR
  APIM --> BOOK
  APIM --> CAMP
  RUN --> POL
  POL --> TOOLS
  TOOLS --> RULES
  TOOLS --> RANK
  TOOLS --> WAVES
  TOOLS --> BOOK
  TOOLS --> EXPL
  RANK --> PRED
  CAMP --> CM
  CAMP --> PRED
  PRED --> FEAT
  CM --> FEAT
  Services --> Ports
  Agent --> Ports
  ML --> PMS
```

*Source: [`diagrams/02-component-architecture.mmd`](diagrams/02-component-architecture.mmd)*

### 3.1 Code layout [PROPOSED]

The PDF guide's module paths are kept where they existed (`app/api/main.py`, `app/bot/webhook.py`, `app/agent/run.py`, `app/rules.py`, `app/eligibility_rules.yaml`, `app/ml/predict.py`). New folders (`domain/`, `ports/`, `adapters/`, `services/`) are added to support local-first development. The guide's single `db.py` (boto3-based) is replaced by the Repositories port and its adapters (DI-01).

```
backend/
  requirements.txt            runtime deps
  requirements-dev.txt        pytest, uvicorn, httpx
  config/
    areas.yaml                areas, coordinates, adjacency       [OPEN] values (OQ-08)
    centres.yaml              centres and donation time slots     [OPEN] values (OQ-11)
    recruitment.yaml          waves, waits, exploration share      [APPROVED]/[PROPOSED] values
    campaign_rules.yaml       rule score for comparison: factors/weights
  app/
    config.py                 Settings from environment variables
    container.py              builds adapters from settings (the only wiring place)
    domain/
      models.py               Pydantic models (Donor, BloodRequest, Contact, Booking, ...)
      enums.py                all enums
      errors.py               domain exceptions
    ports/
      repositories.py  messenger.py  scheduler.py  llm.py  model_store.py  clock.py
      auth.py  agent_trigger.py  secrets.py
    adapters/
      local/    sqlite_store.py  console_messenger.py  local_scheduler.py
                fake_llm.py  file_model_store.py  clocks.py  dev_auth.py
                local_agent_trigger.py  env_secrets.py
      telegram/ client.py (Messenger impl)  polling.py (local runner)
      aws/      dynamodb_store.py  eventbridge_scheduler.py  bedrock_llm.py
                s3_model_store.py  ssm_secrets.py  cognito_auth.py
                lambda_agent_trigger.py
    rules.py  eligibility_rules.yaml
    services/
      areas.py compatibility.py ranking.py waves.py recruitment.py booking.py
      registration.py responses.py interpretation.py explanations.py
      campaigns.py forecasting.py
    agent/
      tools.py  policy.py  run.py
    ml/
      features.py  predict.py  campaign_model.py
    api/
      main.py  auth.py  schemas.py  deps.py
    bot/
      webhook.py  router.py  keyboards.py  templates.py
    cli.py
simulator/   simulate.py  campaigns.py
learning/    train_showup.py  train_campaign.py  job.py  Dockerfile
notebooks/   showup_model.ipynb  campaign_model.ipynb
dashboard/   React app
tests/       unit/  integration/  e2e/  fakes/  fixtures/
template.yaml  samconfig.toml  .github/workflows/
```

### 3.2 Dependency rule

```
entry points  ->  services / agent  ->  ports  <-  adapters
                         |
                         v
                     domain, ml.predict, rules
```

Services, agent, rules and `ml/predict.py` never import adapters, `boto3`, `requests` or FastAPI. Only `container.py` knows which adapter is used.

## 4. Component responsibilities

Logic type: **B** = business logic (deterministic), **ML** = traditional machine learning, **LLM** = language model, **I** = infrastructure.

| Component | Responsibility | Inputs | Outputs | Talks to | Reads | Writes | On failure | Logic |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bot webhook (`bot/webhook.py`) | Receive Telegram updates over HTTPS, verify secret header, pass to router | Telegram update JSON | HTTP 200 / 403 | Router | - | - | Returns 200 after logging so Telegram does not retry forever; 403 on bad secret | I |
| Polling runner (`adapters/telegram/polling.py`) | Local only: fetch updates with `getUpdates` and pass them to the same router | Telegram API | Calls router | Router | - | Offset file | Retries with back-off; requires no webhook set | I |
| Bot router (`bot/router.py`) | De-duplicate by `update_id`, route to registration or responses, answer callbacks | Update dict | Service calls | Registration, Responses, Messenger | ProcessedUpdates | ProcessedUpdates | Unknown update types ignored and logged | B |
| Registration service | Run the registration state machine, STOP / START | chat_id, text / button / phone | Next question | Messenger, Repositories | Donors | Donors | Invalid input repeats the question | B |
| Responses service | Apply button answers and typed replies to contacts; slot choice; reconfirmation answers; late answers | chat_id, callback data or text | Contact updates, booking calls, replies | Interpretation, Booking, Messenger | Contacts, Requests, Bookings | Contacts, Bookings (via Booking) | Invalid or stale callback gets a polite reply, no state change | B |
| Interpretation service | Turn typed text into a validated `Interpretation` | text, context | Interpretation | LLMClient | - | - | LLM error or invalid JSON falls back to keyword rules, then `unclear` | LLM + B (validation) |
| Rules (`rules.py`) | Hard eligibility checks with reasons | Donor, request, today | (ok, reason) | Compatibility | Rules YAML | - | Pure function; config load errors stop startup | B |
| Compatibility service | Which donor blood types may serve a request | Request blood type, policy | Set of donor types | - | Config | - | Pure function | B |
| Ranking service | Score and sort candidates; baseline fallback | Candidates, request | Ranked (donor, score, reasons) | ML predict, Areas | Donors | - | No model: baseline nearest-first | B + ML |
| Waves service | Choose wave members (mixed composition, size limits) | Ranked list, missing, config | Wave list with kinds | - | - | - | Pure function | B |
| Recruitment service | Request creation, target computation, status transitions with version checks | Commands | Updated request | Repositories, Clock | Requests | Requests | Version conflict raises; caller retries once | B |
| Booking service | assign_roles, book_slot, promote_standby, record outcome | Contacts, bookings | Bookings, role changes | Repositories, Messenger | Contacts, Bookings, Donors | Bookings, Contacts, Donors | Idempotent; double booking prevented by key and checks | B |
| Agent policy and tools | Drive a request to its goal; log decisions | wake_up(request_id, step, token) | Tool calls, schedules, decisions | All services, Scheduler | All | Requests, Contacts, AgentDecisions | Any tool error is logged; the agent re-schedules a check (retry with back-off), never leaves a request without a pending check unless terminal | B |
| Explanations service | One-sentence explanations from numbers | Decision facts | Text | LLMClient | - | - | Template sentence if LLM fails | LLM + B |
| Show-up predictor (`ml/predict.py`) | Score a donor-request pair from model JSON | Feature dict | Probability 0..1 | ModelStore | Model JSON | - | Missing or invalid model: baseline score and flag `model_version = "baseline"` | ML |
| Campaign service | Location recommendations by the newest M2, with R for comparison, explanations and staff decisions | Blood types, week | Recommendations | Ranking, Campaign model, Forecasting | Donors, Campaigns, Forecasts | CampaignRecommendations | Missing M2 model: no recommendations, error "No campaign model is trained yet" | B + ML |
| Forecasting service | Weekly demand forecast per blood type | Weekly usage history | Forecast rows | Repositories | Requests, Bookings | DemandForecasts | Too little history: moving average of what exists, flagged | B (statistical) |
| Staff API (`api/main.py`) | HTTP endpoints for the dashboard; auth and roles | HTTPS JSON + token | JSON | Services, Agent trigger | All via services | Via services | Maps domain errors to HTTP codes | I + thin B |
| Dashboard | Staff UI | User actions | API calls | Staff API, Cognito (or dev auth) | - | - | Shows API error messages; retries polling | Presentation |
| Learning job (`learning/job.py`) | Weekly retrain, learned buffer, forecasts, campaign refresh | Schedule | New model versions, metrics | Repositories, ModelStore, Campaign service | Contacts, Bookings, Donors, Campaigns | ModelStore, DemandForecasts, CampaignRecommendations, metrics | Training fails: keeps the previous model, logs the reason | ML + B |
| Simulator | Synthetic donors, request histories, campaigns | Seed, sizes | Seed data, CSV files | Repositories (seed) | - | All tables (seed), CSV | Deterministic with a seed | Offline |

## 5. Ports (interfaces) [PROPOSED]

Full signatures are in [05-api-spec.md §5](05-api-spec.md#5-internal-contracts-ports-and-services).

| Port | Purpose | Local adapter | AWS / real adapter |
| --- | --- | --- | --- |
| `Repositories` (one per entity) | Persist and query entities | `SqliteStore` (stdlib `sqlite3`, JSON documents) | `DynamoDbStore` |
| `Messenger` | Send text, buttons, contact request; answer callbacks | `ConsoleMessenger` / `RecordingMessenger` (tests) | `TelegramMessenger` |
| `Scheduler` | Wake the agent at a time; cancel | `LocalScheduler` (due-jobs table + `tick`) | `EventBridgeScheduler` |
| `LLMClient` | Structured completion | `FakeLLM` (keyword rules, scripted responses in tests) | `BedrockLLM` (Converse API) |
| `ModelStore` | Load and save model JSON with versions | `FileModelStore` (`./var/models/`) | `S3ModelStore` |
| `Clock` | Current time, optional acceleration | `FakeClock`, `AcceleratedClock` | `SystemClock` |
| `SecretProvider` | Read secrets | Environment variables | SSM Parameter Store |
| `Authenticator` | Validate a staff request | `DevAuth` (header `X-Dev-User`, local only) | `CognitoAuth` (JWT via JWKS) |
| `AgentTrigger` | Start an agent wake-up now (from the API or booking service) | `LocalAgentTrigger` (queues a due job, or runs in-process when `AGENT_INLINE=true`) | `LambdaAgentTrigger` (async `lambda:InvokeFunction`) (DI-19) |

```mermaid
flowchart LR
  CORE[Core services<br/>no boto3, no HTTP] --> P1[Repositories port]
  CORE --> P2[Messenger port]
  CORE --> P3[Scheduler port]
  CORE --> P4[LLMClient port]
  CORE --> P5[ModelStore port]
  CORE --> P6[Clock port]
  P1 --> L1[SQLite store - local]
  P1 --> A1[DynamoDB store - AWS]
  P2 --> L2[Console / recording messenger - local]
  P2 --> A2[Telegram messenger - real]
  P3 --> L3[Local scheduler: due-jobs table + tick]
  P3 --> A3[EventBridge Scheduler - AWS]
  P4 --> L4[Fake LLM: keyword rules]
  P4 --> A4[Bedrock Converse - AWS]
  P5 --> L5[File model store - local]
  P5 --> A5[S3 model store - AWS]
  P6 --> L6[Fake / accelerated clock]
  P6 --> A6[System clock]
```

*Source: [`diagrams/16-ports-and-adapters.mmd`](diagrams/16-ports-and-adapters.mmd)*

## 6. AWS deployment architecture [APPROVED]

```mermaid
flowchart LR
  TG[Telegram servers] -->|HTTPS webhook + secret header| LBOT[Lambda: BotWebhookFunction<br/>Function URL]
  BR[Browser] --> CF[CloudFront] --> S3D[(S3: dashboard files)]
  BR -->|sign in| COG[Cognito user pool]
  BR -->|HTTPS + ID token| LAPI[Lambda: StaffApiFunction<br/>Function URL]
  LAPI -->|async invoke| LAG[Lambda: AgentFunction]
  EBS[EventBridge Scheduler<br/>one-time at schedules] --> LAG
  LAG -->|CreateSchedule| EBS
  EBW[EventBridge Scheduler<br/>weekly cron] --> LLJ[Lambda: LearningJobFunction<br/>container image]
  LBOT --> DDB[(DynamoDB tables)]
  LAPI --> DDB
  LAG --> DDB
  LLJ --> DDB
  LAG --> S3M[(S3: model bucket)]
  LLJ --> S3M
  LBOT --> BED[Amazon Bedrock<br/>Converse API]
  LAG --> BED
  LBOT --> SSM[SSM Parameter Store]
  LAG --> SSM
  LAG -->|sendMessage| TGAPI[Telegram Bot API]
  LBOT -->|sendMessage| TGAPI
  CW[CloudWatch Logs] -.- LBOT
  CW -.- LAPI
  CW -.- LAG
  CW -.- LLJ
```

*Source: [`diagrams/03-aws-deployment.mmd`](diagrams/03-aws-deployment.mmd)*

| Logical component | AWS resource | Notes |
| --- | --- | --- |
| Bot webhook | Lambda `BotWebhookFunction` + Function URL (AuthType NONE; secret header checked in code) | Handler `app.bot.webhook.handler` (Mangum) |
| Staff API | Lambda `StaffApiFunction` + Function URL with CORS | Handler `app.api.main.handler`; Cognito JWT checked in code |
| Agent | Lambda `AgentFunction` | Handler `app.agent.run.handler`; invoked async by the API and by Scheduler |
| Scheduler port | EventBridge Scheduler one-time `at()` schedules with `ActionAfterCompletion: DELETE`; IAM role for Scheduler to invoke the agent | Agent needs `scheduler:CreateSchedule`, `scheduler:DeleteSchedule` and `iam:PassRole` |
| Learning job | Lambda from container image `LearningJobFunction`, weekly schedule (Sunday 22:00 Africa/Addis_Ababa) | scikit-learn is too large for a zip package |
| Repositories | DynamoDB tables, provisioned small capacity within always-free limits | See [04-database.md](04-database.md) |
| ModelStore | S3 model bucket | `models/showup/` and `models/campaign/` with versions |
| Dashboard | S3 bucket + CloudFront | Static Vite build |
| Authenticator | Cognito user pool + app client; groups `bank_staff`, `hospital_staff` | No self sign-up |
| LLMClient | Bedrock Converse API, one small in-Region text model | Model ID in config |
| SecretProvider | SSM Parameter Store SecureString: `/demlink/<stage>/telegram_token`, `/demlink/<stage>/telegram_secret` | |
| Logs | CloudWatch Logs with short retention | |
| Infrastructure as code | AWS SAM `template.yaml` | |
| CI/CD | GitHub Actions | |

## 7. Local deployment architecture [PROPOSED]

| Logical component | Local runtime |
| --- | --- |
| Staff API | `uvicorn app.api.main:app --reload --port 8000` |
| Bot | Either (a) fake donor CLI posting updates to the router, no Telegram needed, or (b) polling runner with a real dev bot (`python -m app.adapters.telegram.polling`) |
| Agent | Triggered through `LocalAgentTrigger`; wake-ups executed by `python -m app.cli tick` or `python -m app.cli run-scheduler` (loop) |
| Store | SQLite file `./var/demlink.db` |
| Models | `./var/models/` |
| LLM | `FakeLLM` by default; Bedrock optional with `LLM_PROVIDER=bedrock` once AWS access exists |
| Dashboard | `npm run dev` on port 5173 with `VITE_AUTH_MODE=dev` |

Details: [10-local-development.md](10-local-development.md).

## 8. Cross-cutting concerns

| Concern | Approach |
| --- | --- |
| Configuration | `app/config.py` reads environment variables; YAML files for rules and tunables |
| Idempotency | `ProcessedUpdates` for Telegram; agent wake-up tokens; version numbers on requests; deterministic schedule names |
| Concurrency | Optimistic locking on `BloodRequest.version`; Contacts keyed by (request_id, donor_id) prevent duplicate contacts |
| Time | Clock port; times stored as ISO 8601 with timezone |
| Observability | Structured logs with `request_id`; AgentDecisions table for the staff-visible log |
| Errors | Domain exceptions mapped to HTTP codes; agent failures re-schedule a check |
