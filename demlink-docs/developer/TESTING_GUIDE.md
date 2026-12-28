# Testing guide

## Run the tests

```bash
cd backend
python -m pytest -q                         # everything that works offline (about 1 minute)
python -m pytest tests/unit/test_rules.py   # one file
python -m pytest -k standby                 # tests with "standby" in the name

cd ../dashboard
npm test && npm run build
```

The default run needs no internet, no Telegram and no AWS.

## The levels

| Folder | What it tests | Example |
| --- | --- | --- |
| `tests/unit/` | One rule or one adapter | Is a donor of exactly 65 years allowed? |
| `tests/integration/` | Several parts with a real in-memory database | An urgent request from proposal to reconfirmation |
| `tests/e2e/` | The whole story in one test | From `/start` to a campaign result |
| `tests/external/`, marker `aws` | Real services. Off by default | Is the API on AWS closed without a token? |

## The helpers

| Helper | What it does |
| --- | --- |
| `deps` | A complete DemLink in memory |
| `clock` | Time stands still until the test moves it: `clock.advance(hours=2)` |
| `messenger` | Collects messages instead of sending them |
| `donor_chat(1001)` | Plays a Telegram user: `.register()`, `.tap("ans:yes:r-1")`, `.text("ewo")` |
| `tests/helpers.py` | `add_donor`, `add_request`, `add_yes` for a quick start |

```python
def test_a_donor_who_stopped_gets_no_message(deps, donor_chat, messenger):
    donor_chat(1).register()
    donor_chat(1).text("STOP")
    ...
```

Never use the real time or `sleep` in a test.

## Tests that protect the most

| Test | Protects against |
| --- | --- |
| `test_rules.py` | Contacting someone who must not be contacted |
| `test_architecture.py` | AWS or web code inside the services |
| `repository_suite.py` | SQLite and DynamoDB behaving differently. Both run the same checks |
| `test_simulator.py`: no leakage | A model that looks good because it saw the answers |
| `test_predict.py` | Plain Python giving other scores than scikit-learn |
| `test_router.py`: logs | Names or phone numbers in logs |

[traceability](../docs/traceability.md) lists the test for each requirement.

## Tests with real services

| Command | Needs |
| --- | --- |
| `pytest -m external tests/external/test_telegram_client.py` | A development bot, and your chat ID |
| `pytest -m external tests/external/test_bedrock_live.py` | AWS sign-in and `BEDROCK_MODEL_ID` |
| `pytest -m aws tests/integration/test_dynamodb_store.py` | AWS sign-in, or DynamoDB Local |
| `pytest -m aws tests/integration/test_s3_model_store.py` | `TEST_MODEL_BUCKET` |
| `pytest -m aws tests/external/test_aws_api_smoke.py` | `API_URL`, `WEBHOOK_URL` of a deployed stage |

**DynamoDB without AWS.** [DynamoDB Local](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.html) is a program from Amazon that behaves like the real service:

```bash
docker run -p 8001:8000 amazon/dynamodb-local
AWS_ENDPOINT_URL_DYNAMODB=http://localhost:8001 AWS_ACCESS_KEY_ID=x AWS_SECRET_ACCESS_KEY=x \
  python -m pytest -m aws tests/integration/test_dynamodb_store.py
```

## Manual checks

The dashboard has two checklists: [core](../docs/manual-tests/dashboard-core.md) and [operations](../docs/manual-tests/dashboard-ops.md).

## When a test fails

1. Read the last line that starts with `E`.
2. Run only that test: `pytest path::name -x`.
3. Decide: is the code wrong, or did the requirement change? Change a test only in the second case, and say why in the commit.
