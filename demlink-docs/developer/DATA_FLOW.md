# Data flow

## The tables

| Table | One row is | Written by |
| --- | --- | --- |
| Donors | a registered person | registration, sending (last contact), outcomes (last donation) |
| Requests | a need for blood | staff, agent |
| Contacts | one donor invited for one request | agent creates it, answers change it |
| Bookings | one appointment | booking service only |
| AgentDecisions | one decision with its reason | agent, booking service |
| ProcessedUpdates | a Telegram update that was handled | bot (kept 7 days) |
| Campaigns | a campaign that took place | staff result, simulator |
| CampaignRecommendations | one suggestion | weekly job, staff decision |
| DemandForecasts | expected units per type, week and centre | weekly job |

SQLite and DynamoDB hold the same nine tables. All fields: [04-database](../docs/04-database.md).

```mermaid
erDiagram
  DONOR ||--o{ CONTACT : "is invited"
  REQUEST ||--o{ CONTACT : "invites"
  CONTACT ||--o| BOOKING : "leads to"
  REQUEST ||--o{ AGENT_DECISION : "is explained by"
```

`Contact` is the heart of the system. It stores the score **and the features at the moment of sending**. The model later learns from exactly what was known then, not from what is known today.

## A donor taps "Yes"

```mermaid
sequenceDiagram
  participant T as Telegram
  participant B as bot/router
  participant R as responses
  participant D as Database
  participant A as Agent
  T->>B: update 5012, ans:yes:r-1
  B->>D: is update 5012 new?
  B->>R: handle_button
  R->>D: Contact: intent = yes
  R->>T: which time?
  T->>B: update 5013, slot:r-1:1000
  B->>R: handle_button
  R->>D: Contact: chosen_slot
  R->>A: wake up (check)
  A->>D: role = primary, create Booking
  A->>D: log the decision
```

The bot saves first and wakes the agent afterwards. If waking fails, the job goes to the scheduler, so the answer is never lost.

## A donor writes "ewo, tomorrow at 10"

1. The text goes to the language model with today's date. **No name, no phone number, no blood type.**
2. The answer must fit a fixed schema (`yes`, `no`, `later`, `unclear`, a time, a confidence).
3. Anything else, or a failure → keyword rules.
4. Low confidence → `unclear`, and staff decide on the dashboard.

## The dashboard

It asks the API every 5 to 10 seconds. There is no open connection to keep alive. Names are shortened ("Abebe K."), phone numbers are never sent. Donor IDs contain the chat ID, so only bank staff get them.

## From answers to a better model

```mermaid
flowchart LR
  C[Contacts of finished requests] --> S[Training rows]
  B[Bookings with outcomes] --> S
  S --> T[train_showup] --> Q{at least as good?}
  Q -->|yes| N[current model]
  Q -->|no| K[kept, not used]
  N --> P[ranking of the next request]
```

This is the show-up model. The campaign model works differently: results of campaigns → `train_campaign` → **always** the current model → next recommendations. Whether it passed the comparison with the simpler methods is stored only as a note.

## Where personal data may go

| Place | Names and phones? |
| --- | --- |
| Database | Yes |
| API to bank staff | Shortened name only |
| API to hospital staff | No names |
| Logs, reports, training files | No |
| Language model | No |

In this project all donors are invented anyway (ADR-013).
