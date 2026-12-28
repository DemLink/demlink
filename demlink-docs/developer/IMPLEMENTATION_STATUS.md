# Implementation status

State of 25 December 2026, branch `feat/complete-demlink`. Campaign recommendations: state of 27 December 2026.

**In one sentence:** the complete system runs and is tested on one computer. The code for AWS is written and tested without AWS, but nothing has been deployed.

## What the words mean

| Word | Meaning |
| --- | --- |
| **Tested** | Automatic tests or a browser test ran and passed |
| **Tested offline** | Ran against a stand-in (DynamoDB Local, moto or a stub), never against AWS |
| **Not tried** | Needs an account, a token or a person |

## Slices

| Slice | State | Rests on |
| --- | --- | --- |
| S01 skeleton, S02 store, S03 rules, S04 simulator | Tested | unit tests, shared repository suite |
| S05 registration | Tested. Real Telegram not tried | `test_registration`, `test_telegram_adapter` |
| S06 staff API | Tested | `test_api_requests` |
| S07 ranking and waves | Tested | `test_ranking`, `test_waves`, `test_send_wave` |
| S08 answers and booking | Tested | `test_responses`, `test_booking` |
| S09 typed replies | Tested with keyword rules. Bedrock not tried | `test_interpretation` |
| S10 show-up model | Tested | `test_train_showup`, notebook |
| S11 agent | Tested, with one criterion open (below) | `test_agent_flow` |
| S12 campaigns | Tested. The newest campaign model always recommends (ADR-022) | `test_api_campaigns`, `test_campaign_*` |
| S13, S14 dashboard | Tested in Chrome. Cognito sign-in not tried | manual checklists |
| S15 learning job | Tested | `test_learning_job` |
| S16 evaluation, end to end | Tested. The 90% target was missed | `test_full_flow`, [AI_ML_GUIDE](AI_ML_GUIDE.md) |
| S17 tables, model store | Tested offline | shared suite on DynamoDB Local |
| S18 API, bot, sign-in on AWS | Tested offline | `test_cognito_auth`, built package started locally |
| S19 agent, timers, Bedrock on AWS | Tested offline | `test_eventbridge_adapter`, `test_agent_handler` |
| S20 hosting, delivery, learning image | Template and workflow checked. Image never built | `sam validate --lint`, actionlint |

A person still has to accept each slice in the [roadmap table](../docs/12-roadmap.md).

## Evidence

| Check | Result |
| --- | --- |
| Backend tests, Python 3.12 | 446 passed on 25 December, before the campaign change |
| Backend tests, Python 3.13 | 449 passed on 27 December, with the campaign change |
| Repository suite on DynamoDB Local | 3 passed |
| Agent, API, booking and end-to-end tests with DynamoDB Local instead of SQLite | 152 of 153 passed. The one difference is a check on the order of keys in a map, which DynamoDB does not keep and no code relies on |
| Model store on an S3 stand-in | 1 passed |
| Lambda package built by SAM, started with Python 3.12 against stand-ins | Health 200, no token 401, development header 401, webhook without secret 403, schedules created and cancelled |
| Learning function against stand-ins | Trained and stored a model |
| Dashboard tests and build | 4 passed, build works, 0 known vulnerabilities |
| Dashboard in Chrome against the real API | All steps passed except Cognito. Campaigns checked again on 27 December: accept, reject, calculate again, and the state without a model |
| `sam validate --lint` | Valid |

## Not tried

| What | Why | How to try it |
| --- | --- | --- |
| Deployment to AWS, Cognito, CloudFront, costs | No AWS account | [Runbook](../docs/runbooks/aws-account-setup.md) |
| Bedrock, and the 85% target for typed replies | No account, no model chosen (OQ-13) | `python -m learning.eval_classifier --provider bedrock` |
| Real Telegram chats | No bot token | [SETUP_AND_RUN](SETUP_AND_RUN.md) section 5 |
| Building the learning image | The base image could not be downloaded in the build environment | `sam build` with Docker |
| The deployment workflow | Runs only on GitHub | Set `DEPLOY_ENABLED` |
| Windows | Built and tested on Linux | Run the tests |

## Known limits

1. **Targets missed.** On average 82 to 87% of simulated requests got all their units. The goal was 90%.
2. **S11, criterion 9.** A request for 4 units of O− does not reach Booked with 500 simulated donors: only 4 of 8 confirmed, because few O− donors exist. Common types get there in about an hour.
3. **The campaign model is always used, even when it is weak.** On six simulated data sets it found the best area in 61% of the test weeks, the rules in 52%. It passed the comparison in 3 of the 6. Rules are shown for comparison and never replace it. Without a trained model there are no recommendations. Numbers and limits: [AI_ML_GUIDE](AI_ML_GUIDE.md) section 4.
4. **The bot has no Amharic texts yet.** Donors can choose Amharic, but the messages come in English until a fluent speaker writes them in `app/bot/templates.py` (FR-REG-09, OQ-14). The Amharic keywords for typed replies need a check too, and the consent text needs the mentor.
5. **Several agent runs at once on AWS** could send two waves in rare cases. `AgentConcurrency=1` prevents it, if the account allows it.
6. **Table scans.** Fine for a few thousand donors. After that, indexes are needed.
7. **No quiet hours** (OQ-20) and **no "delete my data"** (OQ-23). Both are needed before real people use it.
8. **Time slots have no limit** (DI-20).
9. **All results come from simulated donors.**

## Tests that were changed

These older tests expected behaviour that the documents do not allow, or tested interfaces that changed:

| Test | Change |
| --- | --- |
| `test_compatibility.py` | Default is exact match. Compatible types were never approved (OQ-06) |
| `donors_small.json` | Expected results follow the documented rules |
| `test_simulator.py`, `test_cli.py` | Rewritten for the new simulator and commands |
| clock and scheduler tests | Adapted to the new interfaces |
| `test_api_campaigns.py`, `test_learning_job.py`, `test_full_flow.py` | Changed on 27 December 2026: the requirement changed, rules no longer replace the campaign model (ADR-022) |

## If the work is continued

Next: a person tries the system on Windows, then with a real bot, then deploys. Every step above says how.
