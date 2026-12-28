# 01. Project overview and requirements

## 1. Problem

Ethiopia collects far less blood than it needs. Capital Ethiopia (November 2026) reported that about 43.1% of the annual requirement was met (about 476,000 units against an estimated demand of 1.1 million). When a specific blood type is needed urgently, staff usually call or post broadly. Three problems follow:

1. The wrong people are contacted: wrong blood type, recently donated, or far away.
2. Not enough people actually come: some who say yes cancel, do not show up, or are deferred at screening (about 20.1% deferral in a study in Hossana, Ethiopia).
3. Nothing is learned: each request starts from zero.

## 2. Solution summary [APPROVED]

DemLink is an AI coordination layer for blood banks:

- Donors register once in a Telegram bot, with consent.
- Staff post a blood request on a web dashboard.
- Deterministic rules list donors who may be contacted.
- A machine-learning model ranks them by how likely they are to actually donate.
- An agent contacts them in waves with Yes / No buttons, books slots, aims for a buffer above the units needed, keeps standby donors, asks for reconfirmation, and escalates to staff when needed.
- An LLM interprets typed replies and writes explanations. It never decides.
- Every week the model is retrained on outcomes, and the system recommends where and when to hold campaigns.
- DemLink identifies **potential donors, not medically approved donors**. Screening and acceptance belong to the blood establishment (EFDA Good Practice Guideline for Blood Establishments, January 2026).

## 3. Positioning [APPROVED]

Existing Ethiopian tools (the national blood service's donor app Adagn; AEBIS / Adin) handle donor registration and records. DemLink complements them with targeted, staged recruitment for a specific request plus learning from outcomes. Whether Adin already does targeted recruitment is unverified (see [OQ-15](13-open-questions.md)).

## 4. Scope

### In scope for the capstone

| Area | Included |
| --- | --- |
| Donor channel | Telegram bot: registration, request answers, slots, reconfirmation, STOP / START, English and Amharic texts |
| Staff channel | Web dashboard: requests, approvals, progress, decision log, unclear replies, outcomes, campaign recommendations, model status |
| Recruitment | Rules, ranking, waves, buffer, standby, reconfirmation, escalation |
| AI/ML | Show-up model, learned buffer, demand forecast, location recommendation, LLM interpretation and explanations |
| Data | Simulated donors, requests, outcomes and campaigns |
| Deployment | Local-first; then staged AWS deployment on the Free plan |

### Out of scope

- Real donor data or a production pilot (needs blood bank approval and a production account).
- Medical screening, donor deferral decisions, lab results, inventory management.
- SMS, voice calls or a mobile app (Telegram only).
- Integration with Adagn or AEBIS (future work).
- Payments of any kind.

## 5. Users and actors

| Actor | Description | Channel | Status |
| --- | --- | --- | --- |
| Donor | Registered volunteer | Telegram bot | [APPROVED] |
| Blood bank staff (`bank_staff`) | Runs recruitment, approves waves, records outcomes, plans campaigns | Dashboard | [APPROVED] |
| Hospital staff (`hospital_staff`) | Creates requests and follows progress | Dashboard | [APPROVED] in the guide; keeping the role is [OPEN] (OQ-02) |
| Admin (team) | Deploys and monitors | AWS console, GitHub | [APPROVED] |
| Scheduler | System actor that wakes the agent and runs weekly jobs | Scheduler port | [APPROVED] |

## 6. Functional requirements

IDs are referenced by slices and tests. "Status" refers to the requirement, not its implementation.

### 6.1 Donor registration and consent (FR-REG)

| ID | Requirement | Status |
| --- | --- | --- |
| FR-REG-01 | A donor starts registration by sending `/start` to the bot. | [APPROVED] |
| FR-REG-02 | Registration is a step-by-step button form in this order: consent, language, name, gender, blood type (8 types plus "I don't know"), date of birth (typed, validated), weight band, last donation band, area, phone (Telegram share-contact button), review. | [APPROVED] |
| FR-REG-03 | The donor's progress is saved after each step, so they can continue later from the same step. | [APPROVED] |
| FR-REG-04 | Invalid input repeats the same question with an error message. | [APPROVED] |
| FR-REG-05 | On review Confirm, `opted_in` becomes `true` and `registration_state` becomes `done`. On Edit, the donor returns to the name step. | [APPROVED] ("Edit returns to name" is the guide's behaviour; editing a single field is [PROPOSED] in OQ-21) |
| FR-REG-06 | `/stop` (or STOP) sets `opted_in = false` immediately; the donor is never contacted again until `/start`. | [APPROVED] |
| FR-REG-07 | `/start` by a registered donor who had stopped sets `opted_in = true` again without repeating the form. | [APPROVED] |
| FR-REG-08 | Consent text explains what is stored, why, and how to stop. Consent time is saved in `consent_at`. | [APPROVED] |
| FR-REG-09 | All bot texts exist in English and Amharic, stored in templates, not in logic. | [APPROVED] |

### 6.2 Blood requests (FR-REQ)

| ID | Requirement | Status |
| --- | --- | --- |
| FR-REQ-01 | Staff create a request with blood type, units needed, deadline, centre and urgency (`normal` or `urgent`). | [APPROVED] |
| FR-REQ-02 | The system sets `confirm_target = ceil(units_needed × buffer_factor)`; buffer factor 1.5 normal and 2.0 urgent, from configuration. | [APPROVED] |
| FR-REQ-03 | Urgent requests start in `AwaitingApproval`; bank staff must approve the first wave. Normal requests start recruiting immediately. | [APPROVED] |
| FR-REQ-04 | Bank staff can cancel a request at any time before `Completed`. | [APPROVED] |
| FR-REQ-05 | The dashboard shows progress: confirmed primary donors vs target, standby count, waves sent, the decision log, and unclear replies. | [APPROVED] |
| FR-REQ-06 | Request states: Created, AwaitingApproval, Recruiting, Escalated, Booked, Completed, Cancelled, with transitions as in [03-data-flows](03-data-flows.md). | [APPROVED] states; exact transitions [PROPOSED] |

### 6.3 Recruitment (FR-RCT)

| ID | Requirement | Status |
| --- | --- | --- |
| FR-RCT-01 | Only donors passing all hard rules may be contacted: opted in, compatible blood type, age 18 to 65, weight band "45 kg or more", at least 90 days since last donation, not contacted in the last 7 days, not already contacted for this request. | [APPROVED] values; weight boundary wording [OPEN] (OQ-05); compatibility beyond exact match [OPEN] (OQ-06) |
| FR-RCT-02 | Candidates are ranked by show-up score; when no model is available, nearest first (baseline). | [APPROVED] |
| FR-RCT-03 | Wave size: add ranked donors until the sum of their scores reaches the number still missing, with at least 5 and at most 40 donors per wave. | [APPROVED]; subtracting expected answers from pending contacts is [PROPOSED] (DI-03) |
| FR-RCT-04 | Waves are "mixed": most donors are top-ranked, and a configurable share are low-history donors. | Requested by the team; meaning is [OPEN] (OQ-07); behaviour in this package is [PROPOSED] |
| FR-RCT-05 | The agent waits between checks: 30 minutes for urgent and 2 hours for normal requests (configurable; accelerated in demo mode). | [APPROVED] |
| FR-RCT-06 | When fewer than 3 hours remain and the target is not met, the request becomes `Escalated` and staff are notified. | [APPROVED] |
| FR-RCT-07 | When no candidates remain, the agent widens the area one step; if already widest, it notifies staff. | [APPROVED]; definition of "one step" is [OPEN] (OQ-09) |
| FR-RCT-08 | When confirmations reach the target, the first confirmations become primary donors and later Yes answers become standby donors. | [APPROVED] |
| FR-RCT-09 | The evening before the deadline, primary donors are asked to reconfirm. A No cancels the booking and promotes the best standby donor. No answer keeps the booking, and staff are told who to call. | [APPROVED]; changed for silent donors by OQ-10 (25 December 2026) |
| FR-RCT-10 | Each agent decision is logged with a one-sentence explanation visible to staff. | [APPROVED] |

### 6.4 Donor responses (FR-RSP)

| ID | Requirement | Status |
| --- | --- | --- |
| FR-RSP-01 | Request messages carry Yes / No buttons. Yes leads to time-slot buttons. | [APPROVED] |
| FR-RSP-02 | Typed replies are interpreted by an LLM into yes / no / later / unclear, with a keyword fallback. | [APPROVED] |
| FR-RSP-03 | Unclear replies appear on the dashboard for bank staff to resolve as Yes or No. | [APPROVED] |
| FR-RSP-04 | Repeated Telegram updates are ignored (idempotency by `update_id`). | [APPROVED] |
| FR-RSP-05 | Answers arriving after the request is Booked, Completed or Cancelled get a polite reply and the correct role (standby or none). | [PROPOSED] (DI-06) |

### 6.5 Outcomes and learning (FR-LRN)

| ID | Requirement | Status |
| --- | --- | --- |
| FR-LRN-01 | Bank staff record each booking outcome: donated, deferred or no-show. Recording `donated` sets the donor's `last_donation_date`. | [APPROVED] outcomes; the date update is [PROPOSED] (DI-08) |
| FR-LRN-02 | A weekly learning job retrains the show-up model and replaces it only if it is at least as good on held-out data. | [APPROVED] |
| FR-LRN-03 | The job recomputes the learned buffer per centre and urgency (between 1.2 and 2.5, only with at least 20 past confirmations). | [APPROVED] |
| FR-LRN-04 | The job updates the weekly demand forecast per blood type. | [APPROVED] |
| FR-LRN-05 | Staff can trigger retraining from the dashboard ("Retrain now") in demo mode. | [APPROVED] |
| FR-LRN-06 | The dashboard shows model version, last training date, test score and a learning curve. | [APPROVED] |

### 6.6 Location recommendation (FR-LOC)

| ID | Requirement | Status |
| --- | --- | --- |
| FR-LOC-01 | The system recommends the top 3 areas, with day, time and reason, for campaigns for blood types likely to run short. | [APPROVED] |
| FR-LOC-02 | Approved method M1: expected donors per area = sum of the show-up scores of eligible, opted-in donors of the needed type. It is an input of M2 and a comparison; the number that staff see comes from M2. | [APPROVED]; changed by Sara on 27 December 2026 (ADR-022) |
| FR-LOC-03 | A rule-based scoring method R with normalised, weighted factors exists as a baseline for comparison. It never replaces M2. | Requested by the team; changed by Sara on 27 December 2026 (ADR-022) |
| FR-LOC-04 | A trained campaign-turnout model M2, trained on synthetic campaigns, predicts donations per candidate campaign and is compared with R and M1. The newest trained M2 makes all recommendations; without one, the system says that no model is trained. | Requested by the team; changed by Sara on 27 December 2026 (ADR-022) |
| FR-LOC-05 | Staff accept or reject recommendations and later record actual donations; results feed learning. | [APPROVED] |
| FR-LOC-06 | Each recommendation shows a plain-language explanation of its main factors. | [APPROVED] |

### 6.7 Staff access (FR-AUTH)

| ID | Requirement | Status |
| --- | --- | --- |
| FR-AUTH-01 | Staff sign in with Cognito (email and password; optional authenticator code). No public sign-up. | [APPROVED] |
| FR-AUTH-02 | Roles come from Cognito groups `bank_staff` and `hospital_staff`. | [APPROVED] |
| FR-AUTH-03 | Locally, a development authentication stub stands in for Cognito and is disabled outside `STAGE=local`. | [PROPOSED] (ADR-021) |

## 7. Non-functional requirements

| ID | Quality | Requirement | Status |
| --- | --- | --- | --- |
| NFR-01 | Cost | Runs at zero cost on the AWS Free plan; $1 budget alert. | [APPROVED] |
| NFR-02 | Responsiveness | Bot answers a button tap within about 2 seconds; dashboard reflects changes within 10 seconds (polling). | [APPROVED] |
| NFR-03 | Reliability | If the LLM fails, buttons and keyword rules still work. If no model exists, the baseline ranks. If a Telegram send fails, the contact is marked failed and the next candidate can be used. | [APPROVED] (send failure handling [PROPOSED]) |
| NFR-04 | Correctness | Every eligibility rule has unit tests; rules run before ranking. | [APPROVED] |
| NFR-05 | Explainability | Each wave shows donor scores and reasons; the model is logistic regression with readable weights. | [APPROVED] |
| NFR-06 | Privacy | Simulated data only; minimal fields; bands instead of exact weight and donation history; no phone numbers or names in logs. | [APPROVED] (logging rule [PROPOSED]) |
| NFR-07 | Security | Token check on every API call; secret header check on the webhook; least-privilege IAM; secrets in SSM or `.env`. | [APPROVED] |
| NFR-08 | Usability | One-tap answers; Amharic and English. | [APPROVED] |
| NFR-09 | Maintainability | One backend package; rules and weights in YAML; LLM model ID in one setting; core logic independent of AWS. | [APPROVED] (core independence from the local-first decision) |
| NFR-10 | Portability | All core features run and are testable locally without AWS. | [APPROVED] (team decision) |
| NFR-11 | Scalability | Fine for a few thousand donors; table scans must be replaced by indexes beyond that. | [APPROVED] |
| NFR-12 | Auditability | Every agent action, staff override and outcome is recorded with time and actor. | [APPROVED] (staff-action audit fields [PROPOSED]) |

## 8. Constraints and assumptions

| Item | Detail | Status |
| --- | --- | --- |
| AWS Free plan | $100 credits at sign-up plus up to $100 more for activities; the plan lasts up to 6 months; not for sensitive data; Bedrock cross-Region inference is not available on the Free plan, so pick a model offered in the chosen Region | [APPROVED] (facts as of late 2026; re-check before setup) |
| Telegram | A bot can only message users who have started it. A bot receives updates either by webhook or by `getUpdates` polling, not both at once | Fact |
| One unit per donor | Each successful donation is counted as one unit | Assumption in the guide; confirm (OQ-18) |
| Single city | Addis Ababa sub-cities as areas | Assumption; area list [OPEN] (OQ-08) |
| Language | English and Amharic | [APPROVED] |
