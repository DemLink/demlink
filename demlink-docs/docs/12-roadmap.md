# 12. Implementation roadmap

## 1. Strategy

1. **Local-first**: S01 to S16 run entirely on a laptop (SQLite, fakes, local scheduler). No AWS account is needed.
2. **Walking skeleton early**: by the end of S11 one simulated request runs from creation to Booked locally.
3. **AWS in four stages**: S17 to S20, each replacing one group of local adapters.
4. **One slice at a time per agent session**: analyse → plan → approval → implement → test → report (see `AGENTS.md`).

## 2. Slice list

| Slice | Name | Main output | Suggested owner | Size |
| --- | --- | --- | --- | --- |
| [S01](slices/S01-project-skeleton.md) | Project skeleton, domain model and ports | Repo layout, config, enums, models, ports, container, CLI skeleton | M5 (with M3) | M |
| [S02](slices/S02-local-store.md) | Local data store and clocks | SQLite repositories, shared repository test suite, clocks, `init-db` | M3 | M |
| [S03](slices/S03-rules-compatibility.md) | Eligibility rules, compatibility, areas and buffer | `rules.py`, `compatibility.py`, `areas.py`, YAML configs | M3 | S |
| [S04](slices/S04-simulator-seed.md) | Donor simulator and seed data | `simulator/simulate.py`, `seed` CLI, `history.csv` | M3 | M |
| [S05](slices/S05-telegram-registration.md) | Telegram channel and registration | Router, registration, templates, console messenger, fake donor CLI, Telegram messenger, polling runner | M1 | L |
| [S06](slices/S06-staff-api-core.md) | Staff API core | FastAPI app, DevAuth, request endpoints, error mapping, reference endpoints | M3 | M |
| [S07](slices/S07-ranking-waves.md) | Ranking, mixed waves and sending | Features, predictor (baseline + JSON model), ranking, wave selection, `send_wave` | M2 | M |
| [S08](slices/S08-responses-booking.md) | Donor responses, booking and outcomes | Answer handling, slots, roles, standby, reconfirmation answers, outcome endpoints | M1 (bot) + M3 (booking) | L |
| [S09](slices/S09-llm-interpretation.md) | LLM response interpretation and explanations | Interpretation service, validation, FakeLLM, Bedrock adapter (offline-tested), unclear-reply endpoints, explanations | M2 | M |
| [S10](slices/S10-showup-model.md) | Show-up model training and evaluation | Notebook, `train_showup.py`, export, file model store, metrics | M2 | M |
| [S11](slices/S11-agent-orchestrator.md) | Agent orchestrator | Policy, tools, local scheduler, wake-ups, approval gate, escalation, reconfirmation scheduling, progress and proposed-wave endpoints | M2 | L |
| [S12](slices/S12-location-recommendation.md) | Donation location recommendation | Campaign simulator, R, M1, M2, campaign service and endpoints, comparison | M3 (with M2) | L |
| [S13](slices/S13-dashboard-core.md) | Dashboard core | Vite app, auth abstraction, API helper, requests list, new request, detail with live progress | M4 | M |
| [S14](slices/S14-dashboard-ops.md) | Dashboard operations and recommendations | Approve wave, unclear replies, outcomes, campaigns, model page | M4 | M |
| [S15](slices/S15-learning-job.md) | Weekly learning job and forecasting | `learning/job.py`, learned buffer, forecasts, model metrics and retrain endpoints | M2 | M |
| [S16](slices/S16-evaluation-e2e.md) | Evaluation harness and local end-to-end | `learning/evaluate.py`, e2e tests, local demo script, report figures | M5 (all) | M |
| [S17](slices/S17-aws-foundation.md) | AWS foundation | Account setup, SAM skeleton, DynamoDB tables and adapter, S3 model store | M5 | M |
| [S18](slices/S18-aws-api-bot-auth.md) | AWS API, bot webhook and Cognito | API and webhook Lambdas, Cognito auth, SSM secrets, Telegram webhook | M5 + M1 | M |
| [S19](slices/S19-aws-agent-scheduler-bedrock.md) | AWS agent, Scheduler and Bedrock | Agent Lambda, EventBridge Scheduler adapter, Lambda agent trigger, Bedrock live | M5 + M2 | M |
| [S20](slices/S20-aws-hosting-cicd.md) | AWS hosting, CI/CD and learning job | S3 + CloudFront dashboard, GitHub Actions deploy, learning-job container and weekly schedule | M5 + M4 | M |

Size: S ≈ 0.5 to 1 day, M ≈ 1 to 2 days, L ≈ 2 to 3 days for one person with an AI coding agent.

## 3. Dependency map

```mermaid
flowchart LR
  S01[S01 Skeleton and ports] --> S02[S02 Domain and local store]
  S02 --> S03[S03 Rules and compatibility]
  S02 --> S04[S04 Simulator and seed data]
  S03 --> S05[S05 Bot registration]
  S02 --> S06[S06 Staff API core]
  S03 --> S07[S07 Ranking and waves]
  S04 --> S07
  S06 --> S07
  S07 --> S08[S08 Responses and booking]
  S05 --> S08
  S08 --> S09[S09 LLM interpretation]
  S04 --> S10[S10 Show-up model]
  S07 --> S11[S11 Agent orchestrator]
  S08 --> S11
  S10 --> S11
  S10 --> S12[S12 Location recommendation]
  S04 --> S12
  S06 --> S13[S13 Dashboard core]
  S11 --> S14[S14 Dashboard ops and recs]
  S12 --> S14
  S13 --> S14
  S10 --> S15[S15 Learning job]
  S12 --> S15
  S11 --> S16[S16 Evaluation and local e2e]
  S09 --> S16
  S14 --> S16
  S15 --> S16
  S16 --> S17[S17 AWS foundation]
  S17 --> S18[S18 AWS API, bot, auth]
  S18 --> S19[S19 AWS agent, Scheduler, Bedrock]
  S19 --> S20[S20 AWS dashboard, CI/CD, learning job]
```

*Source: [`diagrams/14-slice-dependencies.mmd`](diagrams/14-slice-dependencies.mmd)*

### Recommended execution order and parallel tracks

| Phase | Slices (parallel where on one line) | Milestone |
| --- | --- | --- |
| 1. Foundation | S01 → S02 → S03 · S04 | Data, rules and simulated donors exist |
| 2. Channels | S05 · S06 · S07 | Donors can register (fake or dev bot); staff can create requests; a wave can be computed |
| 3. Recruitment loop | S08 · S10 → S09 · S11 | **Walking skeleton**: simulated request reaches Booked locally |
| 4. Intelligence and UI | S12 · S13 → S14 · S15 | Recommendations, dashboard, weekly learning |
| 5. Proof | S16 | Local end-to-end demo and evaluation results |
| 6. Cloud | S17 → S18 → S19 → S20 | Deployed demo on AWS |

S13 (dashboard core) can start right after S06, using mock data, while M2 and M3 work on S07 to S12.

## 4. Mapping to the original 14-day plan

The PDF guide had a 14-day plan with a walking skeleton on day 7, deploying to AWS from day 2. This roadmap keeps the same team ownership and the day-7 skeleton, but it moves AWS later because of the team's local-first decision ([APPROVED]). Suggested mapping, if the 14-day window still applies ([OPEN] OQ-04):

| Days | Slices |
| --- | --- |
| 1 to 2 | S01, S02, S03, S04 |
| 3 to 5 | S05, S06, S07, S13 (mock data) |
| 6 to 7 | S08, S10, S09, S11 (walking skeleton by day 7) |
| 8 to 10 | S12, S14, S15, S16 |
| 11 to 13 | S17, S18, S19, S20 |
| 14 | Demo and report |

If time runs short, cut in this order (from the guide, adapted): campaign recommendations (they need M2, because the rules no longer replace it), automatic learning job on AWS (run locally instead), demand forecast, Amharic personalisation, exploration share (set to 0). Never cut: rules, buttons, agent loop, approval gate, model vs baseline comparison.

## 5. Demo script (from the guide, kept) [APPROVED]

1. (1 min) The problem: about 43% of the requirement met; finding the right donors fast is hard.
2. (1 min) A donor registers in the Telegram bot (screen mirrored).
3. (2 min) Staff create an urgent O- request for 4 units; target shows 8; staff approve the first wave and see scores and the agent's explanation.
4. (2 min) Team phones receive messages; Yes, slot picks; one typed reply classified as yes; one No. Progress updates live; the agent sends wave 2 (accelerated time).
5. (1 min) Target reached; primary and standby; one primary cancels at reconfirmation; standby promoted.
6. (1 min) Outcomes recorded; "Retrain now": new model version, AUC and model-vs-baseline chart.
7. (1 min) Campaign recommendations of the campaign model with expected donors and reasons; staff accept one and reject one; the rule score is for comparison.
8. (1 min) Safety: rules first, staff decide medically, STOP anytime, simulated data, zero cost.

## 6. Slice status table

Agents must not mark slices done; a human fills in "Accepted by" after accepting a slice. What each status rests on is in [IMPLEMENTATION_STATUS](../developer/IMPLEMENTATION_STATUS.md).

| Slice | Status | Accepted by | Date | Notes |
| --- | --- | --- | --- | --- |
| S01 | Built and tested locally | | |  |
| S02 | Built and tested locally | | |  |
| S03 | Built and tested locally | | |  |
| S04 | Built and tested locally | | |  |
| S05 | Built and tested locally | | |  |
| S06 | Built and tested locally | | |  |
| S07 | Built and tested locally | | |  |
| S08 | Built and tested locally | | |  |
| S09 | Built and tested locally | | |  |
| S10 | Built and tested locally | | |  |
| S11 | Built and tested locally | | |  |
| S12 | Built and tested locally | | |  |
| S13 | Built and tested locally | | |  |
| S14 | Built and tested locally | | |  |
| S15 | Built and tested locally | | |  |
| S16 | Built and tested locally | | |  |
| S17 | Built, offline tests pass | | | Code and template ready, not deployed |
| S18 | Built, offline tests pass | | | Code and template ready, not deployed |
| S19 | Built, offline tests pass | | | Code and template ready, not deployed |
| S20 | Built, offline tests pass | | | Code and template ready, not deployed |

## 7. Decisions needed before starting

These must be answered before the listed slice starts (details in [13-open-questions.md](13-open-questions.md)):

| Before | Decide |
| --- | --- |
| S01 | Approve the local-first [PROPOSED] ADRs 016 to 019 and 021 (ports and adapters, SQLite, polling and fake driver, local scheduler, dev auth); OQ-01 name |
| S03 | OQ-05 weight boundary; OQ-06 compatibility policy; OQ-08 area list and coordinates; OQ-17 cooldown override |
| S05 | OQ-14 consent text and Amharic templates (can start with English placeholders); OQ-21 edit behaviour |
| S06 | OQ-02 hospital role; OQ-11 centres and slots |
| S07 | OQ-07 meaning of mixed recruitment (ADR-020); DI-03 and DI-14 |
| S08 | OQ-10 reconfirmation timing and no-answer rule; OQ-19 completion rule |
| S12 | ADR-022 (R factors, weights, M2 model); OQ-12 campaign days, slots and venues |
| S17 | OQ-13 Region and Bedrock model |
