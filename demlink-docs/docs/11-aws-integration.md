# 11. AWS integration and deployment plan

AWS is introduced only after the application works locally (end of S16). It is done in four stages, each a slice. Every stage replaces one group of local adapters and is tested before the next.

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

```yaml
AWSTemplateFormatVersion: "2010-09-09"
Transform: AWS::Serverless-2016-10-31
Parameters:
  Stage: {Type: String, AllowedValues: [dev, demo]}
  BedrockModelId: {Type: String}
  DashboardOrigin: {Type: String, Default: "http://localhost:5173"}
Globals:
  Function:
    Runtime: python3.12
    CodeUri: backend/
    Timeout: 30
    MemorySize: 512
    Environment:
      Variables:
        STAGE: !Ref Stage
        STORE: dynamodb
        MESSENGER: telegram
        SCHEDULER: eventbridge
        LLM_PROVIDER: bedrock
        MODEL_STORE: s3
        AUTH_MODE: cognito
        CLOCK: system
        BEDROCK_MODEL_ID: !Ref BedrockModelId
        TABLE_PREFIX: !Sub "demlink-${Stage}-"
        MODEL_BUCKET: !Ref ModelBucket
Resources:
  # Tables: Donors, Requests, Contacts, Bookings, AgentDecisions, ProcessedUpdates (TTL),
  #         CampaignRecommendations, Campaigns, DemandForecasts   (PROVISIONED, small)
  # ModelBucket, DashboardBucket + CloudFront (S20)
  # UserPool, UserPoolClient, groups bank_staff / hospital_staff (S18)
  # StaffApiFunction  Handler app.api.main.handler   FunctionUrl + CORS (S18)
  # BotWebhookFunction Handler app.bot.webhook.handler FunctionUrl (S18)
  # AgentFunction     Handler app.agent.run.handler  Timeout 120 (S19)
  # SchedulerInvokeRole (scheduler.amazonaws.com may invoke AgentFunction) (S19)
  # LearningJobFunction PackageType Image, weekly ScheduleV2 (S20)
Outputs:
  # Function URLs, UserPoolId, UserPoolClientId, CloudFront URL
```

The complete template is produced incrementally in S17 to S20. Each slice lists the resources it adds.

## 4. IAM permissions per function [APPROVED principle, PROPOSED list]

| Function | Permissions |
| --- | --- |
| StaffApiFunction | CRUD on Requests, Contacts, Bookings, AgentDecisions (read), CampaignRecommendations, Campaigns, DemandForecasts (read), Donors (read, update outcome fields); `lambda:InvokeFunction` on AgentFunction and LearningJobFunction; S3 read on model bucket; `scheduler:DeleteSchedule` (cancel) |
| BotWebhookFunction | CRUD on Donors, Contacts, Bookings, ProcessedUpdates; read Requests; `ssm:GetParameter` on the two parameters; `bedrock:InvokeModel` on the model; `lambda:InvokeFunction` on AgentFunction (promote after cancellation) |
| AgentFunction | CRUD on Requests, Contacts, Bookings, AgentDecisions; read Donors (update `last_contacted_at`, `reachable`); `scheduler:CreateSchedule`, `scheduler:DeleteSchedule`; `iam:PassRole` on SchedulerInvokeRole; `ssm:GetParameter`; `bedrock:InvokeModel`; S3 read model bucket |
| LearningJobFunction | Read all tables; write DemandForecasts, CampaignRecommendations; S3 read/write model bucket |

## 5. EventBridge Scheduler usage [APPROVED]

- One-time schedules: `ScheduleExpression = at(YYYY-MM-DDTHH:MM:SS)`, `ScheduleExpressionTimezone = UTC`, `FlexibleTimeWindow = OFF`, `ActionAfterCompletion = DELETE`, target AgentFunction with the `WakeUp` JSON as input.
- Name: `dl-<stage>-<request_id>-<step>-<epoch_minute>` (max 64 characters; deterministic for idempotency). A `ConflictException` on create means it already exists and is ignored.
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
