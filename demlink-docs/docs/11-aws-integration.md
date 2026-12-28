# 11. AWS integration and deployment plan

AWS is introduced only after the application works locally (end of S16). It is done in four stages, each a slice. Every stage replaces one group of local adapters and is tested before the next.

> **State, December 2026:** all code, the template and the runbooks exist. Nothing is deployed. See [IMPLEMENTATION_STATUS](../developer/IMPLEMENTATION_STATUS.md).

## 1. Stages

| Stage | Slice | What moves to AWS | Local adapters replaced | Exit test |
| --- | --- | --- | --- | --- |
| A. Foundation | S17 | Account, budget, IAM, region, Bedrock model check, SAM skeleton, DynamoDB tables, S3 model bucket | `STORE=dynamodb` (from a laptop), `MODEL_STORE=s3` optional | Repository suite passes against DynamoDB (`pytest -m aws`) |
| B. API, bot and auth | S18 | Staff API and bot webhook as Lambdas with Function URLs; Cognito; SSM secrets; Telegram webhook | `AUTH_MODE=cognito`, `MESSENGER=telegram` in Lambda | Registration and request creation work from a phone and from the local dashboard against AWS |
| C. Agent, timers, LLM | S19 | Agent Lambda; EventBridge Scheduler; Bedrock | `SCHEDULER=eventbridge`, `LLM_PROVIDER=bedrock` | One urgent request runs to Booked on AWS |
| D. Hosting and automation | S20 | Dashboard on S3 + CloudFront; GitHub Actions deploy; learning job container with weekly schedule | Dashboard `VITE_AUTH_MODE=cognito` | Merge to main deploys; weekly job runs once on demand |

## 2. Account preparation (S17, done by M5) [APPROVED]

1. Create the AWS account on the Free plan. Check the current conditions on the AWS site at sign-up time (as of late 2026: $100 credits at sign-up plus up to $100 for activities, plan up to 6 months, most new customers not asked for a card).
2. Choose one Region and use it everywhere. Before choosing, confirm that a small text model is available in Bedrock in that Region, because cross-Region inference is not available on the Free plan. [OPEN] OQ-13.
3. Create an AWS Budget alert at $1.
4. Create IAM Identity Center users (admin for M5, developer for others).
5. Record the Region and model ID in `samconfig.toml` and GitHub Secrets.

## 3. SAM template outline

The template is [`template.yaml`](../../template.yaml) at the root of the repository.

| Slice | Resources |
| --- | --- |
| S17 | 9 DynamoDB tables, model bucket |
| S18 | Cognito user pool, app client and two groups; API and bot functions with Function URLs; permission to read the two SSM parameters |
| S19 | Agent function, role for EventBridge Scheduler, Bedrock permission (only when a model is chosen) |
| S20 | Learning function (container image) with its weekly schedule; dashboard bucket and CloudFront; log groups with 7 days retention |

Function code comes from `build/lambda/`, which `scripts/package_lambda.py` fills with `app/`, `config/` and `requirements.txt`. Pointing `CodeUri` at `backend/` would also upload `.env` and the local database.


## 4. IAM permissions per function [APPROVED principle]

| Function | Permissions |
| --- | --- |
| API | Read and write Requests, Contacts, Bookings, Donors, AgentDecisions, CampaignRecommendations, Campaigns; read DemandForecasts; read the model bucket; start the learning function; Telegram parameters (a cancelled request sends messages); start the agent |
| Bot | Read and write Donors, Contacts, Bookings; read Requests; write ProcessedUpdates and AgentDecisions (a promotion is logged); Telegram parameters; Bedrock; start the agent |
| Agent | Read and write Requests, Contacts, Bookings, Donors, AgentDecisions; read the model bucket; Telegram parameters; Bedrock; start the agent |
| Learning | Read Donors, Requests, Contacts, Bookings, Campaigns; read and write DemandForecasts and CampaignRecommendations; read and write the model bucket |

"Start the agent" means: invoke the agent function, create and delete schedules named `dl-<stage>-*`, list schedules, and pass the scheduler role. The API and the bot need the schedule rights too, because a schedule is the fallback when the agent function cannot be invoked.

## 5. EventBridge Scheduler usage [APPROVED]

- One-time schedules: `ScheduleExpression = at(YYYY-MM-DDTHH:MM:SS)`, `ScheduleExpressionTimezone = UTC`, `FlexibleTimeWindow = OFF`, `ActionAfterCompletion = DELETE`, target AgentFunction with the `WakeUp` JSON as input.
- Name: `dl-<stage>-<request_id>-<step>-<epoch_minute>` (max 64 characters; deterministic for idempotency). A `ConflictException` on create means it already exists and is ignored.
- A wake-up that is already due starts the agent directly. One that is due within a minute runs a minute from now. It must not start early, because an early check would only plan itself again and again.
- Cancelling a request deletes its pending schedules (list by name prefix).
- Weekly learning: SAM `ScheduleV2` event, `cron(0 22 ? * SUN *)`, timezone `Africa/Addis_Ababa`.

## 6. Telegram on AWS

1. Store token and secret in SSM (SecureString).
2. After deploying S18, call `setWebhook` with the BotWebhookFunction URL and `secret_token`.
3. Verify with `getWebhookInfo`.
4. Use separate bots for dev and demo. To return to local polling with the dev bot, call `deleteWebhook`.

## 7. Bedrock

- Converse API through `adapters/aws/bedrock_llm.py`; `temperature 0`, `maxTokens 200`.
- Lambda permission `bedrock:InvokeModel` on the chosen model.
- Costs are paid from Free-plan credits; buttons keep calls rare. Rate limit typed replies per chat.

## 8. CI/CD (S20) [APPROVED]

`.github/workflows/deploy.yml`:

- Deployment runs only when the repository variable `DEPLOY_ENABLED` is `true`.
- On pull request: install Python deps, run `pytest -q` (no external tests); build the dashboard (`npm ci && npm run build`).
- On push to main: same tests, then `sam build && sam deploy --no-confirm-changeset --parameter-overrides Stage=dev ...`, then upload `dashboard/dist` to the dashboard bucket and invalidate CloudFront.
- Credentials from GitHub Secrets (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`). Switching to GitHub OIDC is a later improvement.

## 9. Cost controls

| Control | How |
| --- | --- |
| Budget alert | $1 |
| DynamoDB | Provisioned, small capacity; stay inside always-free (verify current limit) |
| Lambda | Short timeouts; no provisioned concurrency |
| CloudWatch | Log retention 7 days |
| Bedrock | Buttons first; small model; `maxTokens 200`; rate limit |
| Cleanup | `sam delete --stack-name demlink-dev` when not needed |

## 10. Rollback

- `sam deploy` uses CloudFormation; a failed deploy rolls back automatically.
- To roll back code: revert the commit on main; CI redeploys.
- Model rollback: the model store keeps versions; set `current` to the previous version with `python -m app.cli model-rollback --kind showup`.
