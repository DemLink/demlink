# S17. AWS foundation

**Read first**: [11-aws-integration](../11-aws-integration.md) §1 to §4 and §9, [04-database](../04-database.md) §7, [08-security-safety](../08-security-safety.md) §4 and §5, ADR-003, ADR-012, ADR-017.

## 1. Objective and expected outcome

Prepare the AWS account and create the first SAM stack with all DynamoDB tables and the model bucket; implement the DynamoDB repository adapter and the S3 model store; prove they behave like the local adapters by running the shared repository suite against AWS. When done, the local app can run with `STORE=dynamodb` against the dev stack.

## 2. Scope

- Human steps (M5): account on the Free plan, Region choice (OQ-13), $1 budget alert, IAM Identity Center users, AWS CLI and SAM CLI installed for M5.
- `template.yaml` (first version): Parameters, Globals, 9 DynamoDB tables (provisioned small capacity, TTL on ProcessedUpdates), ModelBucket (private, encrypted), Outputs.
- `samconfig.toml` for `dev`.
- `adapters/aws/dynamodb_store.py`: all repository protocols; Decimal conversion; conditional writes; table names from `TABLE_PREFIX`.
- `adapters/aws/s3_model_store.py`: same layout as the file store (`models/<kind>/<version>.json`, `current.json`).
- `container.py`: `STORE=dynamodb`, `MODEL_STORE=s3`.
- Run `pytest -m aws` (repository suite and model store tests) against the dev stack.

## 3. Explicit exclusions

Lambdas, Cognito, Scheduler, Bedrock, hosting (S18 to S20).

## 4. Dependencies and prerequisites

S16 complete (local app proven). OQ-13 decided. Team approval to create AWS resources.

## 5. Components and modules

SAM template, DynamoDB adapter, S3 model store, container.

## 6. Files and folders

```
template.yaml  samconfig.toml
backend/app/adapters/aws/{dynamodb_store,s3_model_store}.py
tests/integration/test_dynamodb_store.py (marker aws)  tests/integration/test_s3_model_store.py (marker aws)
docs/runbooks/aws-account-setup.md
```

## 7. Implementation steps

1. Write the account setup runbook and complete it (human); record Region and account alias (not the account ID) in the runbook.
2. SAM tables: keys per 04 §1; attribute definitions only for keys; billing mode provisioned; capacity small (choose values that keep the total within the always-free allowance current at deployment time, and write the total in the runbook).
3. `sam validate --lint`, `sam deploy --guided` (stage dev), save `samconfig.toml`.
4. DynamoDB adapter: `boto3.resource("dynamodb")`; serialise models to dicts with floats converted to `Decimal(str(x))`; `ConditionExpression="attribute_not_exists(...)"` for creates; `version = :v` for request updates (catch `ConditionalCheckFailedException` → `VersionConflict`); queries per 04 §5 (Query for composite keys, Scan with filters elsewhere, handle pagination with `LastEvaluatedKey`).
5. S3 model store with `put_object` / `get_object`; `current.json` pointer.
6. Run the shared repository suite with `STORE=dynamodb` using test-specific table prefix or cleanup after each test (delete created items).
7. Seed the dev tables from a laptop with `STORE=dynamodb python -m app.cli seed --donors 200 --requests 50 --seed 42` (smaller to save capacity).

## 8. Interfaces, contracts and data structures

Repositories and ModelStore protocols (05 §5). Table names: `demlink-<stage>-<table>` (for example `demlink-dev-donors`).

## 9. Acceptance criteria

1. Stack deploys; outputs list table names and bucket.
2. Budget alert exists (screenshot or CLI output in report).
3. Shared repository suite passes against DynamoDB (`pytest -m aws`).
4. Model store tests pass against S3.
5. Local API runs with `STORE=dynamodb` and lists requests seeded into DynamoDB.
6. No AWS keys or account IDs committed.

## 10. Test scenarios

Same as S02's shared suite, plus: Decimal round trip; pagination over more than 1 MB scan (simulate with page size); TTL attribute set on processed updates.

## 11. Commands

```bash
sam validate --lint
sam build && sam deploy --guided            # first time
pytest -m aws tests/integration/test_dynamodb_store.py tests/integration/test_s3_model_store.py -q
STORE=dynamodb MODEL_STORE=s3 uvicorn app.api.main:app --port 8000
```

## 12. Expected test results

All `aws`-marked tests pass; default suite still passes offline.

## 13. Error handling and edge cases

Throttling (`ProvisionedThroughputExceededException`) → boto3 retries; adapter adds simple back-off for batch seeding. Missing table → clear startup error listing the expected name.

## 14. Security and safety

Least privilege for developer roles; bucket private with encryption; only simulated data seeded; costs checked after the first day.

## 15. Documentation updates

Runbook; capacity numbers in 04 §7 and 11 §9.

## 16. Definition of Done

- [ ] Account prepared, budget alert active
- [ ] Stack with tables and bucket deployed
- [ ] DynamoDB and S3 adapters pass the shared suites
- [ ] Common Definition of Done met
