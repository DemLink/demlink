# S11. Agent orchestrator

**Read first**: [07-agent](../07-agent.md) (all), [03-data-flows](../03-data-flows.md) §2 to §6, [05-api-spec](../05-api-spec.md) §3 (progress, proposed-wave), ADR-010, ADR-011, ADR-019.

## 1. Objective and expected outcome

Implement the agent: wake-up handler, decision policy, remaining tools, scheduling of checks and reconfirmation, approval gate, escalation, widening, deadline handling, error back-off, decision logging, and the local scheduler runner. Complete the progress endpoint and add the proposed-wave endpoint. When done, a simulated request runs locally from creation to Booked and through reconfirmation (the **walking skeleton**).

## 2. Scope

- `agent/policy.py` (`wake_up(job, deps)` per 07 §4 pseudocode), `agent/run.py` (`handler(event, context)` and local entry), `agent/tools.py` (remaining tools: `get_replies`, `assign_roles` wrapper, `request_reconfirmation` wrapper, `promote_standby` wrapper, `schedule_check`, `notify_staff`, `explain_and_log`, `flag_unreconfirmed`).
- Local runner: CLI `tick` (run due jobs once) and `run-scheduler` (loop every 5 s); failed jobs retried up to 3 attempts with back-off.
- `AGENT_INLINE=true` option: `LocalAgentTrigger` runs the wake-up immediately in-process (useful for tests and the fake-donor demo).
- Reconfirmation scheduling (OQ-10 defaults) and `reconfirm_timeout` handling (flag for staff).
- Quiet hours: not implemented unless OQ-20 is decided (leave a hook `next_allowed_send_time`).
- API: `GET /requests/{id}/proposed-wave`; `progress` returns waves and decisions.
- CLI `simulate-request`: creates a request and drives simulated donors' answers using the S04 behaviour functions on the accelerated clock, printing decisions.

## 3. Explicit exclusions

Level 2 LLM tool use; AWS adapters (S19); campaign recommendations inside the agent (S12/S15 call them directly).

## 4. Dependencies and prerequisites

S07, S08, S10 (S09 recommended for explanations; templates suffice otherwise). Decisions: OQ-09 (radius steps default), OQ-10 (defaults), DI-09 (deadline behaviour), DI-04 (proposed wave).

## 5. Components and modules

Agent policy, tools, local scheduler runner, AgentTrigger, Staff API (progress, proposed wave), explanations, booking, waves.

## 6. Files and folders

```
backend/app/agent/{policy,run,tools}.py
backend/app/adapters/local/local_scheduler.py (runner functions)
backend/app/cli.py (tick, run-scheduler, simulate-request)
backend/app/api/main.py (update)
tests/unit/test_policy.py  tests/integration/test_agent_flow.py  tests/integration/test_api_progress.py
```

## 7. Implementation steps

1. `wake_up`: implement 07 §4 exactly; every branch writes an AgentDecision (noop branches at debug level only, not stored, [PROPOSED]).
2. `propose`: build a wave as for `check` and store `proposed_wave` (donor_id, score, kind) on the request; log `proposed`.
3. First `check` after approval for urgent requests: use `proposed_wave` donors (re-checked at send time); clear `proposed_wave` after sending.
4. `get_replies` returns `ReplyStats(confirmed, standby, pending, declined, unclear, yes_unassigned)`.
5. Status changes with version checks: Booked, Escalated; Booked → Recruiting when a cancellation leaves the primaries below target with no standby and time remains (from `promote` step).
6. Widening: `search_radius_level += 1` up to `len(radius_km_by_level) − 1`; log `widen_area`.
7. Waits come from config. Time compression rule ([PROPOSED], decided here to avoid ambiguity): locally use `CLOCK=accelerated` (the clock compresses time, waits are unchanged); on AWS, where the clock cannot be accelerated, divide waits and reconfirmation offsets by `demo_time_factor` only when `DEMO_MODE=true` and `CLOCK=system`. Never apply both.
8. Reconfirmation time: 18:00 local on the day before the deadline; if that is in the past or the deadline is within 12 h → now + 2 h (capped before the deadline − 1 h). Timeout job after 3 h.
9. Error handling: wrap the body; on exception log `error` decision, schedule a `check` 5 minutes later with attempt counter in the token suffix; after 3 consecutive errors notify staff and stop.
10. Runner: `due(now)` → for each job call `wake_up`; mark done or failed; never crash the loop.
11. `simulate-request`: uses `AGENT_INLINE`, accelerated clock, and a loop that answers for simulated donors after a random delay, until the request is Booked, the deadline passes, or a step limit.

## 8. Interfaces, contracts and data structures

07 §3 and §5; 05 §3 progress and proposed-wave. `ReplyStats`:

```python
class ReplyStats(BaseModel):
    confirmed: int; standby: int; pending: int; declined: int; unclear: int; yes_unassigned: int
```

## 9. Acceptance criteria

1. Urgent request: `propose` stores a proposal and sends nothing; approval leads to sending exactly the approved (still eligible) donors.
2. Normal request: first wave sent immediately; checks scheduled at the configured wait.
3. When confirmations reach the target, status Booked, roles assigned, reconfirmation scheduled.
4. When candidates run out, the radius widens; at the last level staff are notified.
5. Less than 3 h to the deadline and short → Escalated plus notification (once).
6. After the deadline → no more waves; decision logged.
7. Duplicate wake-ups produce no duplicate messages or bookings.
8. An exception inside a tool results in an `error` decision and a retry, not a crash.
9. `simulate-request --blood-type O- --units 4 --urgency urgent --auto-approve` reaches Booked locally and prints the decision log.
10. Progress endpoint shows waves (with exploit/explore counts) and decisions.

## 10. Test scenarios

Integration tests with SQLite memory, `RecordingMessenger`, `FakeClock`, in-memory scheduler, scripted donor answers:

| Test | Expected |
| --- | --- |
| propose no send | 0 messages, proposal stored |
| approval gate | check before approval → noop |
| wave → answers → booked | Booked, 8 bookings for 4 urgent units |
| pending-aware wait | after wave 1 with enough pending expected → no wave 2 at first check |
| widening | few nearby donors → radius level 1 |
| no candidates final | notify_staff decision |
| escalation once | single escalate decision |
| deadline passed | no wave, decision logged |
| duplicate wake-up | same token twice → one wave |
| reconfirm flow | reconfirm messages at scheduled time; No → promotion |
| timeout | unanswered reconfirm → flagged decision |
| tool exception | error decision + retry job |
| cancel during recruiting | later wake-ups noop |

## 11. Commands

```bash
pytest tests/unit/test_policy.py tests/integration/test_agent_flow.py tests/integration/test_api_progress.py -q
CLOCK=accelerated DEMO_MODE=true python -m app.cli simulate-request --blood-type O- --units 4 --urgency urgent --auto-approve
python -m app.cli run-scheduler
```

## 12. Expected test results

All pass; the simulation prints a sequence like: proposed → approved → send_wave(…) → wait → send_wave(…) → book → reconfirm.

## 13. Error handling and edge cases

Request deleted or missing → log and stop. Clock jumps (accelerated) → due jobs run in order. Many due jobs at once → processed sequentially. Version conflicts → one retry.

## 14. Security and safety

Approval gate enforced in code (not only in the UI). The agent never records outcomes or changes eligibility. All actions logged.

## 15. Documentation updates

Record chosen defaults for OQ-10 and the demo time approach in 07 and 10.

## 16. Definition of Done

- [ ] Walking skeleton demonstrated with `simulate-request` (output in report)
- [ ] All agent scenarios tested
- [ ] Progress and proposed-wave endpoints complete
- [ ] Common Definition of Done met
