# 03. Data flows and workflows

Each flow lists its trigger, steps, data read and written, and failure handling. Diagram sources are in `diagrams/`.

## 1. Donor registration

```mermaid
stateDiagram-v2
  [*] --> consent: /start
  consent --> language: I agree
  language --> name
  name --> gender
  gender --> blood_type
  blood_type --> dob
  dob --> dob: invalid date
  dob --> weight
  weight --> last_donation
  last_donation --> area
  area --> phone
  phone --> review
  review --> done: Confirm, opted_in = true
  review --> name: Edit
  done --> done: /start re-opts in
```

*Source: [`diagrams/12-registration-state.mmd`](diagrams/12-registration-state.mmd)*

| Step | Bot asks | Input | Saved field | Validation |
| --- | --- | --- | --- | --- |
| consent | Consent text | Button "I agree" (`reg:agree`) | `consent_at` | Only this button advances |
| language | Choose language | `reg:lang:am`, `reg:lang:en` | `language` | Enum |
| name | Full name | Text | `full_name` | 2 to 80 characters, letters, spaces, `'` and `-` ([PROPOSED]) |
| gender | Gender | `reg:gender:male`, `reg:gender:female` | `gender` | Enum |
| blood_type | Blood type | `reg:bt:<type>` | `blood_type` | One of 8 types or `unknown` |
| dob | Date of birth DD/MM/YYYY | Text | `date_of_birth` (ISO date) | Valid calendar date; age 16 to 100 accepted for storage ([PROPOSED]); eligibility age checked later by rules |
| weight | Weight | `reg:w:under_45`, `reg:w:45_or_more` | `weight_band` | Enum; boundary wording [OPEN] OQ-05 |
| last_donation | Last donation | `reg:ld:never`, `reg:ld:under_3_months`, `reg:ld:3_to_6_months`, `reg:ld:over_6_months` | `last_donation_band` and `last_donation_band_at` ([PROPOSED] DI-07) | Enum |
| area | Area | `reg:area:<area_id>` | `area_id` | Must exist in `areas.yaml` |
| phone | Share number | Telegram contact message | `phone` | Contact must belong to the sender (`contact.user_id == from.id`) ([PROPOSED]) |
| review | Summary | `reg:confirm`, `reg:edit` | `opted_in=true`, `registration_state=done` | - |

Data: reads and writes `Donors`; writes `ProcessedUpdates`. Failure: if sending the next question fails, the state is still saved; the next donor message re-sends the current question.

## 2. A blood request end to end

```mermaid
sequenceDiagram
  actor S as Staff
  participant D as Dashboard
  participant A as Staff API
  participant AG as Agent
  participant R as Rules + ranking
  participant M as Messenger (Telegram)
  actor DN as Donor
  participant W as Bot webhook
  participant SC as Scheduler
  S->>D: Create request (O-, 4 units, urgent)
  D->>A: POST /requests
  A->>A: confirm_target = ceil(4 x 2.0) = 8
  A-->>D: status AwaitingApproval
  S->>D: Approve first wave
  D->>A: POST /requests/{id}/approve
  A->>AG: wake_up(request_id, step=check)
  AG->>R: find potential donors, rank
  AG->>M: send wave 1 (Yes / No buttons)
  AG->>SC: schedule check in 30 min
  M->>DN: request message
  DN->>W: taps Yes, picks slot
  W->>W: save Contact (intent yes, slot)
  SC->>AG: wake_up(step=check)
  AG->>AG: confirmed >= target? assign roles, Booked
  AG->>SC: schedule reconfirm (evening before)
  SC->>AG: wake_up(step=reconfirm)
  AG->>M: reconfirmation messages
  S->>D: Record outcomes
  D->>A: POST /bookings/{id}/outcome
```

*Source: [`diagrams/05-request-lifecycle-sequence.mmd`](diagrams/05-request-lifecycle-sequence.mmd)*

```mermaid
stateDiagram-v2
  [*] --> Created
  Created --> AwaitingApproval: urgent
  Created --> Recruiting: normal
  AwaitingApproval --> Recruiting: staff approves wave 1
  AwaitingApproval --> Cancelled: staff cancels
  Recruiting --> Escalated: deadline near and short
  Escalated --> Recruiting: new confirmations, time remains
  Recruiting --> Booked: confirmed >= target
  Escalated --> Booked: confirmed >= target
  Booked --> Recruiting: cancellations and no standby left
  Booked --> Completed: outcomes recorded
  Recruiting --> Cancelled: staff cancels
  Escalated --> Cancelled: staff cancels
  Booked --> Cancelled: staff cancels
  Completed --> [*]
  Cancelled --> [*]
```

*Source: [`diagrams/11-request-state.mmd`](diagrams/11-request-state.mmd)*

### Request state transitions [PROPOSED precise rules; states APPROVED]

| From | To | Trigger | Guard |
| --- | --- | --- | --- |
| (new) | AwaitingApproval | POST /requests | urgency = urgent |
| (new) | Recruiting | POST /requests | urgency = normal; agent woken immediately |
| AwaitingApproval | Recruiting | POST /requests/{id}/approve | caller is bank_staff |
| Recruiting | Escalated | agent check | `deadline - now < escalate_before` (3 h) and confirmed < target |
| Escalated | Recruiting | agent check | not used in MVP ([PROPOSED] keep Escalated until Booked or deadline) |
| Recruiting / Escalated | Booked | agent check | confirmed primaries ≥ target |
| Booked | Recruiting | promote_standby | a primary cancelled and no standby left and deadline not passed |
| Booked | Completed | POST /bookings/{id}/outcome | every primary booking has a final outcome ([PROPOSED]); or staff closes the request (OQ-19) |
| any non-terminal | Cancelled | POST /requests/{id}/cancel | bank_staff |

Where the deadline passes while Recruiting or Escalated, the agent stops sending waves, logs the decision, and leaves the request for staff to close ([PROPOSED] DI-09).

## 3. Urgent donor recruitment workflow

```mermaid
flowchart TD
  A[Staff creates urgent request] --> B[Compute confirm_target<br/>ceil units x 2.0]
  B --> C[Status AwaitingApproval]
  C --> D[Agent proposes wave 1<br/>shown to staff with scores]
  D --> E{Staff approves?}
  E -->|no / cancel| X([Cancelled])
  E -->|yes| F[Status Recruiting]
  F --> G[Hard filter: compatibility,<br/>eligibility, availability]
  G --> H[Rank by show-up score<br/>baseline if no model]
  H --> I[Build mixed wave<br/>size from score sum]
  I --> J[Send messages with Yes / No]
  J --> K[Schedule check in 30 min]
  K --> L[Wake up: count confirmations]
  L --> M{confirmed >= target?}
  M -->|yes| N[Assign primary and standby<br/>Booked, schedule reconfirm]
  M -->|no| O{less than 3 h<br/>to deadline?}
  O -->|yes| P[Escalated: notify staff]
  O -->|no| Q{candidates left?}
  P --> Q
  Q -->|yes| G
  Q -->|no| R[Widen area one step<br/>or notify staff]
  R --> G
```

*Source: [`diagrams/06-urgent-recruitment.mmd`](diagrams/06-urgent-recruitment.mmd)*

1. Staff create an urgent request. `confirm_target = ceil(units_needed × 2.0)`.
2. The API stores the request as `AwaitingApproval` and invokes the agent with `step=propose`.
3. The agent computes candidates and a proposed first wave (same logic as a normal wave) and stores it on the request as `proposed_wave` (donor IDs, scores, kinds) ([PROPOSED] DI-04). No messages are sent.
4. Bank staff review the proposal on the dashboard and approve or cancel.
5. On approval the status becomes `Recruiting` and the agent sends the approved wave (re-checking eligibility at send time; donors who became ineligible are dropped and logged).
6. The agent schedules a check 30 minutes later (urgent wait).
7. Each check follows the agent decision flow ([07-agent.md](07-agent.md)).

## 4. Mixed recruitment wave workflow (ADR-020)

```mermaid
flowchart TD
  A[Ranked eligible candidates<br/>not yet contacted] --> B[effective_missing =<br/>target - confirmed - pending expected]
  B --> C{effective_missing <= 0?}
  C -->|yes| Z([No wave now: wait])
  C -->|no| D[Split candidates]
  D --> E[Exploit pool:<br/>top by show-up score]
  D --> F[Explore pool:<br/>low-history donors]
  E --> G[Take exploit donors until<br/>score sum covers share]
  F --> H[Take explore donors<br/>exploration_share of wave]
  G --> I[Merge, dedupe,<br/>clip 5 to 40]
  H --> I
  I --> J[Record wave_slot_kind<br/>exploit or explore on Contact]
  J --> K[Send wave]
  K --> L[Outcomes later train model<br/>on both kinds]
```

*Source: [`diagrams/07-mixed-wave.mmd`](diagrams/07-mixed-wave.mmd)*

The team asked for a "mixed recruitment strategy". The PDF guide does not define it. This package specifies **Interpretation A (exploit + explore)** as the default, fully configurable and switchable off, pending approval:

- **Exploit part**: top-ranked donors by show-up score.
- **Explore part**: a share of the wave (default 20%, `exploration_share` in `recruitment.yaml`) taken from eligible donors with little history (`past_contacts < 3`), chosen at random with a seeded generator, so the model keeps learning about new donors and the same reliable donors are not asked every time.
- For **urgent** requests, the explore share defaults to 10% (`exploration_share_urgent`).
- Setting both shares to 0 gives the pure ranked wave from the PDF guide.

Algorithm (see `services/waves.py` in [05-api-spec §5](05-api-spec.md#54-services)):

1. `effective_missing = confirm_target - confirmed_primaries - expected_from_pending` (pending = contacted, unanswered, inside the response window; expected = sum of their scores) ([PROPOSED] DI-03; set `subtract_pending: false` to follow the guide exactly).
2. If `effective_missing <= 0`, send nothing and wait.
3. `explore_n = round(wave_target_size × share)` where `wave_target_size` comes from the score-sum rule; at least 1 if the wave has 5 or more donors and the share is above 0.
4. Exploit donors are added in rank order until their score sum reaches `effective_missing × (1 - share)`; explore donors fill the rest.
5. Merge, remove duplicates, clip to `[min_wave_size, max_wave_size]` = [5, 40].
6. Each Contact stores `wave_slot_kind = exploit | explore`, so evaluation can separate them.

Alternative interpretations listed in OQ-07: (B) mixing exact-type and compatible-type donors; (C) mixing channels (bot plus staff phone calls).

## 5. Telegram interaction and response processing

```mermaid
sequenceDiagram
  participant T as Telegram
  participant W as Webhook / polling runner
  participant RT as bot/router.py
  participant IDS as ProcessedUpdates
  participant REG as registration
  participant RSP as responses
  participant INT as interpretation
  participant L as LLM
  participant DB as Repositories
  T->>W: update JSON
  W->>W: verify secret header (webhook mode)
  W->>RT: handle_update(update)
  RT->>IDS: seen(update_id)?
  alt duplicate
    RT-->>W: ignore, 200
  else new
    alt callback_query (button)
      RT->>T: answerCallbackQuery
      RT->>RSP: handle_button(chat_id, data)
      RSP->>DB: validate contact + request state, save answer
    else /stop or /start
      RT->>REG: opt_out / start
    else registering
      RT->>REG: handle step
    else free text
      RT->>RSP: handle_typed(chat_id, text)
      RSP->>INT: interpret(text, context)
      INT->>L: structured JSON request
      L-->>INT: JSON
      INT->>INT: validate schema, enums, confidence
      INT-->>RSP: Interpretation or unclear
      RSP->>DB: save intent, flag for staff if unclear
    end
    RT->>IDS: mark(update_id)
  end
```

*Source: [`diagrams/09-telegram-interaction.mmd`](diagrams/09-telegram-interaction.mmd)*

Routing rules for `bot/router.py`:

| Update | Condition | Handler |
| --- | --- | --- |
| any | `update_id` already processed | ignore, return |
| `callback_query` | data starts with `reg:` | registration |
| `callback_query` | data starts with `ans:`, `slot:`, `rc:` | responses |
| `callback_query` | unknown prefix | answer callback, log, ignore |
| `message` | text is `/stop` or `STOP` (any case) | registration.opt_out |
| `message` | text is `/start` or `START` | registration.start |
| `message` | has `contact` | registration (phone step) |
| `message` | donor exists and `registration_state != done` | registration step |
| `message` | donor registered, free text | responses.handle_typed |
| `message` | unknown chat, not `/start` | reply "send /start to register" |

Every callback is answered with `answerCallbackQuery` first.

### Which request does a typed reply belong to? [PROPOSED] (DI-05)

The most recent Contact for that donor whose request is not terminal and whose `intent` is `none`, `later` or `unclear`. If none exists, reply "Thanks, we have no open request for you right now" and log it. If the donor has several open contacts, use the most recent and note it in the decision log.

### Response handling rules

| Situation | Behaviour |
| --- | --- |
| Yes button, request Recruiting / Escalated / AwaitingApproval* | intent=yes, then send slot buttons; role assigned later by the agent |
| Slot button | chosen_slot saved; reply with confirmation text |
| No button | intent=no; thank the donor |
| Yes after the request is Booked | intent=yes; role=standby; reply "we have enough donors; we may call you if someone cancels" |
| Any answer after Completed / Cancelled | no state change; reply "this request is closed, thank you" |
| Same answer twice | no change (idempotent) |
| Changed answer before roles are assigned | last answer wins; history kept in `reply_history` |
| Changed answer after booking (Yes → No) | handled as a cancellation: booking cancelled, `promote_standby` |
| Typed reply | interpretation (LLM → validation → fallback); `yes` with a time preference stores the preference and still asks for a slot button; `unclear` goes to staff |
| Stale callback (contact not found, wrong donor) | answer callback, polite message, no state change |

*AwaitingApproval cannot receive answers because nothing was sent yet; listed for completeness.

## 6. Reconfirmation and standby

1. When the request becomes Booked, the agent schedules `step=reconfirm` at the reconfirmation time (default 18:00 local the day before the deadline, or 2 hours after booking if the deadline is less than 12 hours away; OQ-10).
2. Each primary donor gets "Still coming at HH:MM?" with `rc:yes:<booking_id>` / `rc:no:<booking_id>`.
3. The agent schedules `step=reconfirm_timeout` after the reconfirmation window (3 hours; OQ-10).
4. Yes: booking `reconfirmed`. No: booking `cancelled`, then `promote_standby`. No answer by timeout: the booking stays and staff are told (OQ-10, because cancelling a donor who just did not read the message may lose a donor).
5. `promote_standby` offers the slot to the standby donor with the highest score; if none, the request returns to Recruiting when there is time.

```mermaid
stateDiagram-v2
  [*] --> booked: donor picks slot and is primary
  booked --> reconfirmed: reconfirm Yes
  booked --> cancelled: reconfirm No or no answer
  reconfirmed --> cancelled: donor cancels
  booked --> donated: staff outcome
  reconfirmed --> donated: staff outcome
  booked --> deferred: staff outcome
  reconfirmed --> deferred: staff outcome
  booked --> no_show: staff outcome
  reconfirmed --> no_show: staff outcome
  cancelled --> [*]
  donated --> [*]
  deferred --> [*]
  no_show --> [*]
```

*Source: [`diagrams/13-booking-state.mmd`](diagrams/13-booking-state.mmd)*

## 7. Outcome recording

1. Bank staff open "Record outcomes" and set each booking to donated, deferred or no-show.
2. `donated` sets the donor's `last_donation_date` to the slot date and increments `past_donations` ([PROPOSED] DI-08).
3. When every primary booking has a final outcome, the request becomes Completed and `units_donated` is set.

## 8. Weekly learning

```mermaid
flowchart LR
  A[Agent contacts<br/>ranked donors] --> B[Donors reply,<br/>come or not]
  B --> C[Staff record outcomes]
  C --> D[Weekly learning job]
  D --> E[Show-up model v+1<br/>if not worse]
  D --> F[Learned buffer]
  D --> G[Demand forecast]
  D --> H[Campaign model v+1<br/>always used]
  E --> A
  F --> A
  G --> I[Location recommendations]
  H --> I
  I --> J[Campaign results] --> D
```

*Source: [`diagrams/15-learning-loop.mmd`](diagrams/15-learning-loop.mmd)*

1. Trigger: Sunday 22:00 Africa/Addis_Ababa (AWS) or `python -m app.cli learn` (local), or "Retrain now".
2. Export finished contacts with outcomes; build features ([06-ai-ml §2](06-ai-ml.md)).
3. Train the show-up model; evaluate on the newest 20% by time; compare with the current model.
4. Save the new version only if its AUC is not lower than the current one; always save metrics.
5. Recompute the learned buffer; update forecasts; retrain the campaign model, which is always put in use (its comparison with the simpler methods is saved as a note); refresh recommendations.

## 9. Donation location recommendation

```mermaid
flowchart TD
  A[Weekly job or staff request] --> G{Campaign model<br/>trained?}
  G -->|no| N0[No campaign model<br/>is trained yet]
  G -->|yes| B[Forecast: blood types<br/>likely short next weeks]
  B --> C[For each area:<br/>eligible opted-in donors of type]
  C --> F[Method M1<br/>sum of show-up scores]
  F --> E[Newest campaign model M2<br/>predicts donations for<br/>every day and time]
  E --> H[Rank areas by M2<br/>with their best day and time]
  C --> D[Rule-based score R<br/>for comparison only]
  H --> K[Top 3 recommendations<br/>with explanation]
  D -.->|shown next to it| K
  K --> L{Staff accept?}
  L -->|accept| M[Campaign held,<br/>actual donations recorded]
  L -->|reject| N[Status rejected]
  M --> O[Next training learns<br/>from the result]
```

*Source: [`diagrams/08-location-recommendation.mmd`](diagrams/08-location-recommendation.mmd)*

The rule score never replaces the model. Without a trained model there are no recommendations.

Detailed in [06-ai-ml.md §3](06-ai-ml.md#3-donation-location-recommendation).

## 10. Details settled while building

| Situation | Behaviour |
| --- | --- |
| A donor said yes but picked no time yet | Counts as an expected answer when the next wave is sized |
| Less than half a donor is missing | The agent waits instead of sending the minimum wave of 5 |
| The deadline is before the first time slot of its day | The slots of the day before are offered |
| A donor who already said yes writes free text | Staff see it under unclear replies. The booking stays |
| A booked donor sends STOP | No more invitations. The booking stays until the donor cancels it or staff record an outcome |
| A booked donor cancels | The best standby donor is promoted at once and the promotion is logged. If there is none, the agent wakes up and the request goes back to Recruiting |
| No candidates left, or no time slot left | Staff are told once. The notice is not repeated while nothing changes |
| Simulated donors | Chat IDs start at 900,000,000,000, so they never collide with real chats |
