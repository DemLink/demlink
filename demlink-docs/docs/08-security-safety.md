# 08. Security, privacy and safety

## 1. Data protection

| ID | Requirement | Status |
| --- | --- | --- |
| SEC-01 | Only simulated donor data in any environment until a pilot is approved by the blood bank (the AWS Free plan is not meant for sensitive data) | [APPROVED] |
| SEC-02 | Minimal fields: weight and last donation stored as bands; no medical history, no national ID | [APPROVED] |
| SEC-03 | Phone numbers, Telegram chat IDs and full names are never written to logs; logs use `donor_id` | [PROPOSED] |
| SEC-04 | The Staff API never returns `phone` or `telegram_chat_id`; names are shortened (`display_name`) and shown only to bank_staff | [PROPOSED] |
| SEC-05 | Donor data is never sent to LLM services outside AWS, or to any service that trains on inputs; the LLM receives only the reply text and request type and date | [APPROVED] |
| SEC-06 | Encryption in transit (HTTPS everywhere) and at rest (DynamoDB and S3 default encryption) | [APPROVED] |
| SEC-07 | `ProcessedUpdates` expire after 7 days (TTL); local `var/` folder is git-ignored | [PROPOSED] |

## 2. Consent

| ID | Requirement |
| --- | --- |
| CON-01 | A donor is contacted only after registering and confirming (`opted_in = true`) [APPROVED] |
| CON-02 | STOP takes effect immediately and is checked at send time, not only at selection time [APPROVED + PROPOSED send-time check] |
| CON-03 | Consent text states what is stored, why, who sees it, and how to stop. The final wording needs review by the mentor or blood bank [OPEN] OQ-14 |
| CON-04 | A "delete my data" command is not in the guide; recommended for a real pilot [OPEN] OQ-23 |

## 3. Authentication and authorisation

| Area | Measure | Status |
| --- | --- | --- |
| Staff sign-in | Cognito user pool; no self sign-up; optional TOTP | [APPROVED] |
| Token check | Every API call verifies the Cognito ID token (signature via JWKS, issuer, audience, expiry) | [APPROVED] |
| Roles | Cognito groups `bank_staff`, `hospital_staff`; endpoint role table in 05 | [APPROVED] |
| Local auth | `DevAuth` reads `X-Dev-User`; refuses to start unless `STAGE=local` and `AUTH_MODE=dev` | [PROPOSED] ADR-021 |
| Webhook | Secret token header compared in constant time (`hmac.compare_digest`) | [APPROVED] check; constant-time [PROPOSED] |
| Callback data | Never trusted for identity; the donor is derived from the chat ID | [PROPOSED] |
| CORS | Allowed origins: CloudFront URL and `http://localhost:5173` only (not `*` after the first deploy) | [APPROVED] intent |

## 4. Secrets

| Secret | Local | AWS |
| --- | --- | --- |
| Telegram bot token | `.env` (`TELEGRAM_BOT_TOKEN`) | SSM `/demlink/<stage>/telegram_token` |
| Webhook secret | `.env` (`TELEGRAM_WEBHOOK_SECRET`) | SSM `/demlink/<stage>/telegram_secret` |
| AWS deploy keys | not needed locally | GitHub Secrets |
| Cognito IDs | `.env` / Vite `.env.local` (not secret, but per environment) | SAM outputs |

Rules: `.env` and `.env.local` are git-ignored; `.env.example` has placeholders; never print secrets; rotate the bot token with BotFather if it leaks.

## 5. Infrastructure security (AWS)

- Least-privilege IAM per Lambda (only the tables and actions it uses).
- The agent's `iam:PassRole` permission is limited to the Scheduler role.
- No public S3 buckets except through CloudFront origin access.
- AWS Budgets alert at $1; short CloudWatch log retention.
- Separate dev and demo stages (separate bots and tables).

## 6. AI safety

| ID | Rule |
| --- | --- |
| AIS-01 | The LLM never decides eligibility, bookings, roles or status (enforced by architecture: interpretation returns only a validated enum and time) |
| AIS-02 | Donor text is treated as data; prompt-injection attempts can only produce one of four intents |
| AIS-03 | Low-confidence or invalid LLM outputs become `unclear` for staff |
| AIS-04 | LLM-written messages use approved templates as the base; the LLM may only personalise greetings (optional, [APPROVED] in guide; can be disabled with `LLM_PERSONALISE=false`) |
| AIS-05 | The ML model only ranks donors who already passed the rules |
| AIS-06 | Exploration in mixed waves only draws from eligible donors |
| AIS-07 | All agent decisions are logged and explainable |
| AIS-08 | Model training data and results are labelled "simulated" in the UI and reports |

## 7. Medical safety

| ID | Rule |
| --- | --- |
| MED-01 | DemLink identifies *potential* donors only; the message wording must not suggest the donor is approved |
| MED-02 | Eligibility values (age 18 to 65, weight 45 kg, 90 days) must be confirmed with the blood bank before any pilot [OPEN] OQ-05 |
| MED-03 | Compatible-type substitution only if bank staff choose it per request [OPEN] OQ-06 |
| MED-04 | The bot never gives medical advice; questions are answered with "please ask the blood bank staff" (template) |
| MED-05 | Female-specific and health-related deferral criteria are left to staff screening; the bot does not ask about them [APPROVED intent] |

## 8. Abuse and robustness

- Rate limit per chat for typed replies sent to the LLM (for example at most 10 per hour; [PROPOSED]) to control cost.
- Input length limit 500 characters for interpretation.
- Unknown callback prefixes are ignored.
- The webhook always returns quickly to avoid Telegram retry storms.

## 9. Safety checklist for the demo

- Only simulated data present.
- STOP works instantly (tested).
- Rules filter before ranking (tested).
- Urgent first wave needs approval (tested).
- No secrets in Git (checked).
- Budget alert active.
