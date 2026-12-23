# S18. AWS API, bot webhook and Cognito

**Read first**: [11-aws-integration](../11-aws-integration.md) §3, §4 and §6, [08-security-safety](../08-security-safety.md) §3 and §4, [05-api-spec](../05-api-spec.md) §1 and §4.3, ADR-002, ADR-005, ADR-007.

## 1. Objective and expected outcome

Deploy the Staff API and the bot webhook as Lambda functions with Function URLs, add the Cognito user pool with staff groups, implement the Cognito authenticator and SSM secret provider, and switch the dev bot from polling to the webhook. When done, a phone can register with the dev bot through AWS, and the local dashboard (in Cognito mode) can sign in and create requests against the AWS API.

## 2. Scope

- SAM: `StaffApiFunction` (`app.api.main.handler`), `BotWebhookFunction` (`app.bot.webhook.handler`), Function URLs (AuthType NONE), CORS for the API (localhost for now), environment variables, IAM policies (11 §4), Cognito `UserPool` (no self sign-up, email sign-in), `UserPoolClient` (no secret, for the SPA), groups `bank_staff` and `hospital_staff`, SSM parameter references.
- `adapters/aws/cognito_auth.py`: JWT verification with PyJWT `PyJWKClient` (issuer, audience = client ID, `token_use == "id"`, expiry), groups from `cognito:groups`.
- `adapters/aws/ssm_secrets.py`: `SecretProvider` reading SecureString parameters once per cold start.
- `AgentTrigger` in AWS for this stage: until S19, use a `NoopAgentTrigger` that logs (requests will not progress on AWS yet) ([PROPOSED]).
- Telegram: `setWebhook` with URL and secret; `getWebhookInfo` check (runbook).
- Create two test staff users (one per group) in the console; temporary passwords shared privately.

## 3. Explicit exclusions

Agent Lambda, Scheduler, Bedrock (S19); dashboard hosting (S20).

## 4. Dependencies and prerequisites

S17. OQ-02 (groups). A dev bot token stored in SSM by M5 (never in Git).

## 5. Components and modules

Lambdas, Cognito, SSM, Telegram webhook, auth adapter, secret adapter.

## 6. Files and folders

```
template.yaml (update)
backend/app/adapters/aws/{cognito_auth,ssm_secrets}.py
backend/app/adapters/local/noop_agent_trigger.py (or aws stub)
tests/unit/test_cognito_auth.py  tests/external/test_aws_api_smoke.py (marker aws)
docs/runbooks/telegram-webhook.md
```

## 7. Implementation steps

1. Store parameters: `aws ssm put-parameter --name /demlink/dev/telegram_token --type SecureString --value ...` (and the secret) — done by a human.
2. Add functions, URLs, policies and Cognito to the template; outputs: API URL, webhook URL, user pool ID, client ID.
3. Cognito authenticator: unit tests with locally generated RSA keys and tokens (no AWS needed).
4. Deploy; call `GET /health` and `GET /me` with a real token (obtained by signing in through the dashboard in Cognito mode).
5. Delete any webhook-less polling usage for the dev bot: `setWebhook` with the webhook URL and secret; verify with `getWebhookInfo`.
6. Register from a phone; check the Donors table.
7. Dashboard `.env.local`: `VITE_AUTH_MODE=cognito`, pool and client IDs, `VITE_API_URL` = API URL; sign in; create a request (stays in its initial state without the agent).
8. Update CORS to the exact local origin.

## 8. Interfaces, contracts and data structures

Authenticator (05 §5.2); webhook contract (05 §4.3); API contract unchanged.

## 9. Acceptance criteria

1. Phone registration through the webhook works end to end on AWS.
2. Requests without a valid token get 401; hospital user approving gets 403.
3. Webhook rejects calls without the secret (403).
4. Secrets read from SSM; none in environment variables or code.
5. CloudWatch logs show request IDs and no phone numbers or names.

## 10. Test scenarios

Unit: valid token, expired token, wrong audience, wrong issuer, access token instead of ID token, missing groups. AWS smoke (manual marker): health, me, create request, webhook 403 without secret.

## 11. Commands

```bash
sam build && sam deploy
curl -s https://api.telegram.org/bot$TOKEN/getWebhookInfo     # token from a secure local shell variable
pytest tests/unit/test_cognito_auth.py -q
pytest -m aws tests/external/test_aws_api_smoke.py -q
```

## 12. Expected test results

Unit tests pass; smoke tests pass when run manually with credentials.

## 13. Error handling and edge cases

Cold start latency on the webhook: keep handler import light; Telegram retries if no 200 within its timeout, so idempotency (ProcessedUpdates) matters. JWKS fetch failure → 401 with a log entry; cache keys.

## 14. Security and safety

No self sign-up; temporary passwords changed at first sign-in; constant-time secret check; least-privilege IAM; CORS restricted.

## 15. Documentation updates

Runbooks; outputs recorded in 11 (without secrets).

## 16. Definition of Done

- [ ] API and webhook live on AWS with auth and secrets
- [ ] Phone registration and dashboard sign-in verified
- [ ] Common Definition of Done met
