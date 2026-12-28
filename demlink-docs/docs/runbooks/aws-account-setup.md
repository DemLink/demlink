# Runbook: AWS account and first deployment

Status: **not carried out yet.** The template and adapters are tested offline only (see [IMPLEMENTATION_STATUS](../../developer/IMPLEMENTATION_STATUS.md)). A person with account rights does these steps.

## 1. Prepare the account

1. Create the account on the Free plan and check its current conditions on the AWS site.
2. Choose one Region (OQ-13). Check in the Bedrock console that a small text model can be called there directly, without a cross-Region inference profile. Enable access to it if AWS asks for that.
3. Create a budget alert at $1: Billing → Budgets → Zero-spend or monthly cost budget.
4. Create users in IAM Identity Center: an administrator for deployments, and developers with less access.
5. Install the AWS CLI, the SAM CLI and Docker. Docker is needed to build the learning image.
6. Sign in: `aws configure sso`. Check with `aws sts get-caller-identity`.

Write here: Region `____`, account alias `____`, Bedrock model `____`. Never write the account ID or keys.

## 2. Store the Telegram secrets

Create the development bot with BotFather first. The commands read the values without showing them or keeping them in the shell history (bash or Git Bash):

```bash
read -rs TOKEN  && aws ssm put-parameter --type SecureString --name /demlink/dev/telegram_token  --value "$TOKEN"
read -rs SECRET && aws ssm put-parameter --type SecureString --name /demlink/dev/telegram_secret --value "$SECRET"
unset TOKEN SECRET
```

For the secret, use a long random text of letters and digits, for example from `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

Do this before the deployment. The API, bot and agent functions read the token when they start.

## 3. Deploy

```bash
export AWS_REGION=<region>
sam validate --lint
python scripts/package_lambda.py
sam build
sam deploy --parameter-overrides Stage=dev BedrockModelId=<model id>
```

Without `BedrockModelId`, typed replies are read with keyword rules.

`package_lambda.py` copies only `app/`, `config/` and `requirements.txt`. Never point `CodeUri` at `backend/` directly: that would put your `.env` into the package.

## 4. Fill the tables with simulated data

```bash
cd backend
STORE=dynamodb TABLE_PREFIX=demlink-dev- python -m app.cli seed --donors 200 --requests 50 --seed 42
```

The tables are small on purpose, so AWS slows down long writes and this can take several minutes. If it stops with a throttling error, raise the write capacity of `contacts` in the console for the moment, and set it back afterwards.

## 5. Create staff users

Cognito console → user pool `demlink-dev` → Users → Create user. Add each user to `bank_staff` or `hospital_staff`. A user without a group can sign in but may do nothing. Share the temporary password privately. It must be changed at the first sign-in.

## 6. Check

- [ ] `pytest -m aws tests/integration/test_dynamodb_store.py` (makes and deletes its own tables)
- [ ] `TEST_MODEL_BUCKET=<ModelBucketName> pytest -m aws tests/integration/test_s3_model_store.py`
- [ ] `API_URL=... WEBHOOK_URL=... pytest -m aws tests/external/test_aws_api_smoke.py`
- [ ] Connect the bot: [telegram-webhook](telegram-webhook.md)
- [ ] Look at Billing the next day and write down the cost

## 7. Automatic deployment

In the GitHub repository settings add the secrets `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and `AWS_REGION`, the variable `BEDROCK_MODEL_ID` if you have a model, and the variable `DEPLOY_ENABLED` = `true`. From then on every merge to `main` deploys the dev stage.

## 8. Capacity

| | Read units | Write units |
| --- | --- | --- |
| Donors, Contacts, Bookings | 2 each | 2 each |
| The other six tables | 1 each | 1 each |
| One stage | 12 | 12 |
| dev and demo together | 24 | 24 |

The free allowance is 25 read and 25 write units per Region, for the whole paying account ([DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/provisioned), checked in December 2026).

New accounts can often run only a few functions at the same time and may not reserve any of that. If your account allows it, deploy with `AgentConcurrency=1`. Agent runs then wait for each other, which rules out a double wave when several donors answer in the same second.

## 9. Remove everything

Empty both buckets, then run `sam delete --stack-name demlink-dev`. Delete the two SSM parameters.
