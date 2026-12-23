# S08. Donor responses, booking and outcomes

**Read first**: [03-data-flows](../03-data-flows.md) §5 to §7, [05-api-spec](../05-api-spec.md) §3 (bookings, outcome) and §4, [07-agent](../07-agent.md) §5 (assign_roles, book_slot, promote_standby, request_reconfirmation), [13-open-questions](../13-open-questions.md) OQ-10, OQ-18, OQ-19, DI-05, DI-06, DI-08, ADR-015.

## 1. Objective and expected outcome

Handle donor answers (Yes / No / slot / reconfirmation), late, duplicate and changed answers, role assignment (primary and standby), bookings, standby promotion, reconfirmation messages, outcome recording and request completion. Typed replies use the keyword interpreter for now (S09 adds the LLM). When done, a request's confirmations can be collected and turned into bookings and outcomes locally.

## 2. Scope

- `services/responses.py`: `handle_button` (`ans:`, `slot:`, `rc:`), `handle_typed` (finds the open contact per DI-05, calls `interpretation.interpret`, which in this slice is the keyword version), late-answer rules.
- `services/booking.py`: `assign_roles`, `book_slot`, `promote_standby`, `request_reconfirmation`, `handle_reconfirm_answer`, `record_outcome`, `on_request_cancelled` (cancellation messages), completion check.
- `services/interpretation.py` (minimal): `interpret(text, ctx, llm=None)` using keyword rules only.
- Templates: `ask_slot`, `slot_confirmed`, `standby_notice`, `reconfirm`, `promoted`, `request_closed`, `request_cancelled`, `no_open_request`.
- API: `GET /requests/{id}/bookings`, `POST /bookings/{id}/outcome`.
- Router: replace S05 stubs.

## 3. Explicit exclusions

LLM interpretation and unclear-reply endpoints (S09); scheduling reconfirmation times and timeouts (S11 calls `request_reconfirmation`).

## 4. Dependencies and prerequisites

S05, S07. Decisions: OQ-11 slots (placeholders), OQ-19 completion rule (default: all primary outcomes recorded), OQ-18 (one donation = one unit), OQ-10 (no-answer behaviour is S11's; this slice handles explicit answers).

## 5. Components and modules

Responses, booking, interpretation (keyword), templates, Staff API (bookings and outcome).

## 6. Files and folders

```
backend/app/services/{responses,booking,interpretation}.py
backend/app/bot/router.py (update)  backend/app/bot/templates.py (update)
backend/app/api/main.py (update)
tests/unit/test_responses.py  tests/unit/test_booking.py
tests/integration/test_answer_flow.py  tests/integration/test_api_outcomes.py
```

## 7. Implementation steps

1. Parse callback data strictly (regex per prefix); invalid → polite `bad_input`, no change.
2. `ans:yes:<rid>`: load donor by chat, contact `(rid, donor_id)`; if missing → `no_open_request`. If request terminal → `request_closed`. Append to `reply_history`; set `intent=yes`, `answer_source=button`, `answered_at`; if request Booked → `role=standby`, send `standby_notice`; else send `ask_slot` with slots from the request's centre (`slot:<rid>:<HHMM>`, slot date = deadline's date; slots after the deadline are excluded).
3. `slot:<rid>:<HHMM>`: requires `intent=yes`; set `chosen_slot`; send `slot_confirmed`. If the donor is already primary, update the booking's `slot_time` too.
4. `ans:no:<rid>`: set `intent=no`; if the donor had a booking (primary), cancel it and call `promote_standby`.
5. Changed answers: last answer wins before roles are assigned; after a booking, Yes→No is a cancellation (step 4); No→Yes is treated as a new Yes.
6. `assign_roles(rid)`: contacts with `intent=yes` and `chosen_slot`, ordered by `answered_at`; the first `confirm_target − current primaries` become primary (create booking `b-<rid>-<donor_id>`, status `booked`); the rest become standby. Never demote an existing primary.
7. `promote_standby(rid)`: best standby by `show_up_score` (ties by `answered_at`); make primary, create or reuse booking, send `promoted`; return the contact or None.
8. `request_reconfirmation(rid)`: send `reconfirm` (`rc:yes:<rid>` / `rc:no:<rid>`) to primaries whose booking is `booked` and `reconfirm_sent_at` is empty; set `reconfirm_sent_at` on the booking (add the field, [PROPOSED]).
9. `rc:yes` → booking `reconfirmed`; `rc:no` → booking `cancelled`, contact role `none`, `promote_standby`.
10. `record_outcome(booking_id, outcome, user)`: only from booked or reconfirmed; set status, audit fields; `donated` → donor `last_donation_date = slot date`, `past_donations += 1`, request `units_donated += 1`; then if every primary booking is final → request Completed.
11. `on_request_cancelled(rid)`: send `request_cancelled` to donors with active bookings; set bookings `cancelled`.
12. `handle_typed`: per DI-05; keyword interpretation; `yes` → same as Yes button (store `preferred_time_note`); `no` → as No; `later` → intent later, thank; `unclear` → `needs_staff_review=True`, reply "thanks, staff will check" ([PROPOSED] template `unclear_ack`).
13. After any change that could reach the target (new yes+slot), trigger the agent `check` via `AgentTrigger`, deduplicated by the token's epoch minute ([PROPOSED]; S11 handles the check).

## 8. Interfaces, contracts and data structures

05 §4.1 callback formats; 05 §5.4 booking and responses signatures; 05 §3 bookings and outcome endpoints. Booking gains `reconfirm_sent_at: datetime | None` (update 04 §4.4).

## 9. Acceptance criteria

1. Yes → slot buttons; slot → confirmation; No → thanks.
2. `assign_roles` with target 8 and 10 yes+slot contacts → 8 primaries (first 8 by `answered_at`), 2 standby, 8 bookings.
3. Yes after Booked → standby and `standby_notice`.
4. Any answer after Completed / Cancelled → `request_closed`, no change.
5. Duplicate button tap → no extra booking or message beyond an idempotent acknowledgement.
6. Reconfirm No → booking cancelled and best standby promoted with a `promoted` message.
7. Outcome `donated` updates donor and request; when all primaries are final → Completed.
8. Outcome on a cancelled booking → 409.
9. Typed "yes" behaves like the Yes button; typed "maybe" → flagged for review.

## 10. Test scenarios

Use `FakeDonorDriver`, `RecordingMessenger`, `FakeClock`, SQLite memory.

| Test | Expected |
| --- | --- |
| yes → slot → confirm | contact intent yes, chosen_slot set |
| slot without yes | ignored with bad_input |
| slot after deadline excluded | not offered |
| no | intent no |
| yes then no before roles | intent no |
| primary says no | booking cancelled, standby promoted |
| assign roles ordering | first by answered_at |
| never demote | re-run assign_roles: same primaries |
| late yes after booked | standby |
| closed request | request_closed |
| reconfirm yes / no | reconfirmed / cancelled + promote |
| promote with no standby | returns None |
| outcome donated | donor updated, units_donated 1 |
| completion | all primaries final → Completed |
| typed reply no open request | no_open_request |
| API outcome roles | hospital 403 |

## 11. Commands

```bash
pytest tests/unit/test_responses.py tests/unit/test_booking.py tests/integration/test_answer_flow.py tests/integration/test_api_outcomes.py -q
```

## 12. Expected test results

All pass.

## 13. Error handling and edge cases

Two taps at the same time (rare) → conditional booking create prevents duplicates; version conflicts on request counters → retry once. Messenger failure when sending `ask_slot` → the yes is still saved; the donor can type or tap again. Deadline changed? Not supported (requests are immutable except status).

## 14. Security and safety

Donor identity from chat ID only. Outcomes only by bank_staff. Cancellation messages do not reveal other donors.

## 15. Documentation updates

Add `reconfirm_sent_at` to 04 §4.4; add `unclear_ack` and `no_open_request` to 05 §4.2.

## 16. Definition of Done

- [ ] All answer paths and booking functions implemented and tested
- [ ] Outcome endpoints implemented
- [ ] Common Definition of Done met
