# 07. Agent design

## 1. What the agent is

The DemLink agent is a **goal-driven, deterministic orchestrator**. It has a goal per request: reach `confirm_target` confirmed primary donors before the deadline, then keep the bookings healthy until the donation time. Each time it is woken, it observes the state, picks actions using fixed policy code, calls tools, logs its decisions and schedules its next wake-up. It does not run continuously.

- [APPROVED] Level 1: the decision policy is Python code; the LLM only writes explanation sentences.
- [APPROVED as optional] Level 2: LLM tool-calling through Bedrock Converse, only after Level 1 is complete. Level 2 is **not** specified as a slice in this package. If the team wants it later, it needs its own ADR. Even then the LLM may only call the same tools, rules still filter first, and the approvals below still apply.

## 2. Responsibilities

| The agent does | The agent never does |
| --- | --- |
| Builds and sends waves | Decides medical eligibility |
| Decides wave size and timing | Changes eligibility rules or thresholds |
| Widens the search area (within config limits) | Contacts donors who failed a rule |
| Escalates to staff | Sends the first wave of an urgent request without approval |
| Assigns primary and standby roles | Records outcomes (staff only) |
| Schedules reconfirmation and promotes standby donors | Accepts compatible-type substitutes unless staff set them on the request |
| Logs every decision with a reason | Lets an LLM output change state |

## 3. Wake-up contract

```python
class WakeUp(BaseModel):
    request_id: str
    step: Literal["propose", "check", "reconfirm", "reconfirm_timeout", "promote"]
    token: str                     # f"{request_id}:{step}:{scheduled_epoch_minute}"
```

Sources: Staff API (create, approve), Scheduler (timers), Booking service (promote after a cancellation). Locally: in-process call plus `cli tick`. On AWS: Lambda async invoke and EventBridge Scheduler payload.

## 4. Decision flow

```mermaid
flowchart TD
  W[wake_up request_id, step, token] --> L[Load request with version]
  L --> T{terminal status?<br/>Booked, Completed, Cancelled}
  T -->|yes, step not reconfirm/promote| Q([Exit, log no-op])
  T -->|no| S{step}
  S -->|reconfirm| RC[tool request_reconfirmation] --> Q2([Exit])
  S -->|promote| PR[tool promote_standby] --> CHK
  S -->|check| CHK[tool get_replies:<br/>confirmed, pending]
  CHK --> G{confirmed >= target?}
  G -->|yes| AR[tool assign_roles] --> BK[status Booked] --> SR[tool schedule_check reconfirm] --> Q3([Exit])
  G -->|no| DL{deadline near?}
  DL -->|yes| ES[status Escalated<br/>tool notify_staff]
  DL -->|no| FC
  ES --> FC[tool find_potential_donors]
  FC --> EM{candidates?}
  EM -->|none| WD[widen area or notify staff]
  EM -->|some| RK[tool rank_donors]
  WD --> RK
  RK --> WV[build wave]
  WV --> AP{approval needed?<br/>first urgent wave}
  AP -->|yes and not approved| PEND[save proposed wave,<br/>AwaitingApproval] --> Q4([Exit])
  AP -->|no or approved| SW[tool send_wave]
  SW --> EX[tool explain + notify_staff]
  EX --> NX[tool schedule_check next]
  NX --> Q5([Exit])
```

*Source: [`diagrams/10-agent-decision.mmd`](diagrams/10-agent-decision.mmd)*

Pseudocode for `agent/policy.py` (`wake_up`):

```
WAKE_UP(job):
  req = repos.requests.get(job.request_id)
  if req is None: log error; return
  if job.step == "propose":
      if req.status != AwaitingApproval: noop
      wave = BUILD_WAVE(req); req.proposed_wave = wave; save(req); log("proposed"); return
  if req.status in {Completed, Cancelled}: log noop; return
  if job.step == "reconfirm": tools.request_reconfirmation(req); schedule reconfirm_timeout; return
  if job.step == "reconfirm_timeout": tools.flag_unreconfirmed(req); return
  if job.step == "promote": tools.promote_standby(req)          # then continue as check
  if req.status == AwaitingApproval: noop; return                # never send before approval
  if req.status == Booked and job.step == "check": noop; return

  stats = tools.get_replies(req)        # confirmed, pending, declined, unclear, yes_unassigned
  tools.assign_roles(req)               # first yes+slot become primary up to target
  if stats.confirmed >= req.confirm_target:
      set status Booked; tools.schedule_check(req, reconfirm_time(req), "reconfirm"); log; return
  if now >= req.deadline:
      log("deadline passed"); notify_staff; return              # DI-09
  if req.deadline - now < escalate_before and status != Escalated:
      set status Escalated; tools.notify_staff(req, "only X of Y confirmed")
  missing = effective_missing(req, stats)
  if missing <= 0:
      tools.schedule_check(req, now + wait(req), "check"); log("waiting for pending replies"); return
  candidates = tools.find_potential_donors(req)
  if not candidates:
      if req.search_radius_level < max_radius: req.search_radius_level += 1; save; log("widen"); candidates = ...
      else: tools.notify_staff(req, "no more candidates"); schedule check; return
  ranked = tools.rank_donors(candidates, req)
  wave = waves.choose_wave(ranked, missing, cfg, urgent, rng)
  tools.send_wave(req, wave)            # creates contacts, sends messages, increments current_wave
  tools.explain_and_log(req, facts)
  tools.schedule_check(req, now + wait(req), "check")
```

## 5. Tools and their contracts

All tools are plain Python functions in `agent/tools.py`, wrapping services. Each is idempotent or guarded.

| Tool | Signature (simplified) | May be called when | Effects | Idempotency / guard |
| --- | --- | --- | --- | --- |
| find_potential_donors | `(req) -> list[Donor]` | Status Recruiting, Escalated, or AwaitingApproval (propose) | None (read only) | Pure |
| rank_donors | `(donors, req) -> list[RankedDonor]` | After find | None | Pure; deterministic order |
| send_wave | `(req, picks) -> WaveResult` | Status Recruiting / Escalated; for urgent wave 1 only after approval | Creates Contacts (`create` fails if one exists), sends messages, sets `last_contacted_at`, increments `current_wave` with version check | A donor already contacted is skipped; a re-run sends nothing new |
| get_replies | `(req) -> ReplyStats` | Any non-terminal | None | Pure |
| assign_roles | `(req) -> RoleAssignment` | Recruiting, Escalated, Booked | Sets role primary or standby on Contacts with `intent=yes` and `chosen_slot`, ordered by `answered_at`; creates Bookings for primaries | Deterministic booking IDs; existing roles never downgraded |
| book_slot | `(contact) -> Booking \| None` | Called by assign_roles and promote_standby only | Creates Booking | Conditional create |
| request_reconfirmation | `(req) -> int` | Status Booked | Sends reconfirm messages to primaries with status `booked` | Skips bookings already reconfirmed or messaged (flag `reconfirm_sent_at`) |
| promote_standby | `(req) -> Contact \| None` | After a cancellation | Highest-score standby → primary; booking created; message sent; decision logged | Does nothing while the target is met |
| schedule_check | `(req, at, step) -> str` | Any non-terminal | Scheduler entry | Deterministic name from token; duplicate creation ignored |
| notify_staff | `(req, text) -> None` | Any | AgentDecision with action `notify_staff` (shown on dashboard) | Duplicate text within 30 min suppressed ([PROPOSED]) |
| explain_and_log | `(req, facts) -> AgentDecision` | After any action | AgentDecision; LLM phrasing with template fallback | - |
| recommend_campaigns | `(week) -> list[...]` | Weekly job, staff trigger | CampaignRecommendations | Deterministic rec_id; overwrite proposed ones for the same week |

## 6. Decision boundaries

| Decision | Who decides | Bounds |
| --- | --- | --- |
| Wave size | Agent policy | 5 to 40 per wave |
| Wait between checks | Config | urgent 30 min, normal 120 min |
| Widening the area | Agent policy | Up to `max_radius_level` (config, [OPEN] OQ-09) |
| Escalation | Agent policy | Fixed threshold; staff decide what to do next |
| First urgent wave | **Staff approval** | Agent only proposes |
| Unclear replies | **Staff** | Agent does not guess |
| Compatible-type donors | **Staff**, per request | [OPEN] OQ-06 |
| Cooldown override for urgent requests | **Staff** (if approved) | [OPEN] OQ-17 |
| Outcomes | **Staff** | - |
| Cancelling a request | **Staff** | - |

## 7. Workflow state and persistence

| State | Where |
| --- | --- |
| Request status, wave number, search radius, proposed wave, version | Requests item |
| Who was contacted, when, with which score and features, answers, roles | Contacts |
| Bookings and reconfirmation | Bookings |
| Decision history | AgentDecisions |
| Pending wake-ups | Scheduler (EventBridge schedules or LocalScheduledJobs) |

The agent keeps no memory between wake-ups other than this stored state, so any wake-up can run on a fresh Lambda.

## 8. Retry and failure handling

| Failure | Handling |
| --- | --- |
| Version conflict on request update | Reload and retry the step once; if it fails again, log `error` and schedule a check in 2 minutes |
| Telegram send fails (network, 5xx) | Contact saved with `delivery_status = failed`; not counted as pending; the next wave may include another donor; retry is not automatic ([PROPOSED]) |
| Telegram 403 (blocked) | Contact failed; donor `reachable = false` ([PROPOSED] DI-11) |
| LLM failure in explanations | Template sentence |
| Model store unavailable | Baseline ranking; decision log says "baseline used" |
| Unhandled exception in wake_up | Logged with request_id; the same step runs again 5 minutes later (max 3 consecutive errors, then notify staff and stop scheduling) ([PROPOSED]) |
| Duplicate wake-up (Scheduler at-least-once, Lambda retry) | All tools are idempotent; noop decisions are logged at debug level only |
| Lambda async invoke retries | Same as duplicates |

## 9. Human-in-the-loop requirements

1. Urgent first waves require bank_staff approval (FR-REQ-03).
2. Unclear typed replies require staff resolution (FR-RSP-03).
3. Outcomes are recorded only by staff (FR-LRN-01).
4. Campaign recommendations are accepted or rejected by staff (FR-LOC-05).
5. Escalations notify staff; the agent does not take extra measures beyond its bounds.
6. Every decision is visible on the dashboard with a reason.

## 10. Details settled while building

- Topics of `notify_staff`: `no_candidates`, `no_slots`, `deadline_passed`, `unreconfirmed`, `stopped`.
- A donor's answer wakes the agent. It does not start a new wave while the last wave is still fresh.
- The booking service promotes a standby donor in the moment of the cancellation. The step `promote` is only needed when nobody could take the place.
- If the agent cannot be started directly, the wake-up goes to the scheduler, so no event is lost.
- **Several agent runs at the same time.** Locally the runs come one after another. On AWS two donors who answer in the same second can start two runs. Contacts and bookings cannot be created twice, but two runs could each send a wave. `AgentConcurrency=1` in `template.yaml` rules this out if the AWS account allows reserved concurrency.
