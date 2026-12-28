# System workflow

## 1. A donor registers

`/start` → consent → language → name → gender → blood type → birth date → weight → last donation → area → phone → review → done.

Every answer is saved, so a donor can stop and go on later. Only "Confirm" at the end makes the donor reachable (`opted_in`). STOP ends all invitations at once, START brings the donor back.

Code: `services/registration.py`. One small function handles each step.

## 2. A blood request

```mermaid
stateDiagram-v2
  [*] --> AwaitingApproval: urgent
  [*] --> Recruiting: normal
  AwaitingApproval --> Recruiting: bank staff approve
  Recruiting --> Booked: enough confirmed
  Recruiting --> Escalated: under 3 hours left
  Escalated --> Booked: enough confirmed
  Booked --> Recruiting: a donor cancels, nobody on standby
  Booked --> Completed: all outcomes recorded
  Escalated --> Completed: staff close it
  Recruiting --> Cancelled
```

Staff can cancel at any time before Completed.

### Example: 4 units of O−, urgent

| Step | What happens | Code |
| --- | --- | --- |
| 1 | Hospital staff create the request. Target = 4 × 2.0 = 8 | `services/recruitment.py` |
| 2 | The agent prepares a first wave and stops. **Nobody gets a message** | `agent/policy.py` `_propose` |
| 3 | Bank staff see names, scores and reasons, and approve | `POST /requests/{id}/approve` |
| 4 | The rules are checked again for each donor, then the invitations go out | `agent/tools.py` `send_wave` |
| 5 | Donors tap Yes and pick a time. Or they write, and the text is interpreted | `services/responses.py`, `interpretation.py` |
| 6 | Every answer wakes the agent. Otherwise it wakes every 30 minutes (2 hours if normal) | `_check` |
| 7 | 8 confirmed: status Booked. Later yes answers go on standby | `services/booking.py` |
| 8 | 18:00 the evening before: "Are you still coming?" One says no, the best standby donor takes the place | `_reconfirm`, `promote_standby` |
| 9 | Staff record donated, deferred or no-show. The request is Completed | `record_outcome` |

## 3. What the agent decides at a check

It stops at the first line that applies:

1. Waiting for approval, or already Booked → do nothing.
2. Enough confirmed → Booked, plan the reconfirmation.
3. Deadline passed → tell staff, send nothing more.
4. Under 3 hours left → Escalated, tell staff, **and go on**.
5. The last wave is still fresh → look again later.
6. Open answers will probably be enough → wait.
7. Candidates found → send a wave.
8. None found → widen the area (5, 10, 20 km, whole city). If that is not enough, tell staff.

Each decision is stored with its numbers and one sentence for staff.

### How big is a wave?

Add up the scores of the best donors until they reach the number still missing, with at least 5 and at most 40 donors. If 3 are missing and everyone has a score of 0.3, that makes 10 donors. Donors who may still answer count with their score, so the system does not invite too many.

Part of each wave (20%, or 10% if urgent) goes to donors with little history. Otherwise the model would never learn anything about new donors.

## 4. When something goes wrong

| Problem | What happens |
| --- | --- |
| Telegram sends an update twice | The second one is ignored (`update_id`) |
| A donor taps twice, or a wake-up runs twice | Same result as once |
| A donor blocked the bot | Marked unreachable, not invited again until they write |
| The language model fails | Keyword rules. If they are unsure, staff decide |
| No show-up model, or a damaged one | Nearest donors first |
| No campaign model, or a damaged one | No recommendations. Staff see "No campaign model is trained yet" |
| The agent fails | Again after 5 minutes. After 3 failures in a row staff are told |
| Two people change a request at once | The second change is tried once more on the new version |

## 5. Every week

Sunday 22:00: train the show-up model → train the campaign model → learn the buffer → forecast demand → recommend campaigns → save a report. If one step fails, the others still run. A new **show-up model** is used only if it is at least as good as the current one. A new **campaign model** is always used.

### From recommendation to campaign

1. The newest campaign model ranks the areas for the blood types that may run short, and suggests a day and time. The rule score is shown for comparison and never replaces the model.
2. Without a trained campaign model there are no recommendations, and staff see "No campaign model is trained yet".
3. Blood bank staff accept (with an optional place) or reject. Only `bank_staff` can do this, and a decision is final.
4. A new calculation replaces only open proposals. Accepted, rejected and finished ones stay.
5. After the campaign day staff record the number of donations. The next training learns from it.

Code: `services/campaigns.py`, `learning/train_campaign.py`.
