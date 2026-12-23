# S05. Telegram channel and registration

**Read first**: [03-data-flows](../03-data-flows.md) §1 and §5, [05-api-spec](../05-api-spec.md) §4, [08-security-safety](../08-security-safety.md) §2 to §4, [10-local-development](../10-local-development.md) §6, ADR-004, ADR-018.

## 1. Objective and expected outcome

Build the donor channel: update router with de-duplication, the registration state machine, STOP / START, message templates, the console and recording messengers, a fake donor CLI, the real Telegram messenger, the polling runner and the webhook app. When done, a donor can register end to end through the fake CLI with no internet, and through a real dev bot with polling.

## 2. Scope

- `bot/router.py` (`handle_update(update: dict, deps)`), routing table 03 §5, except `ans:`, `slot:`, `rc:` and free text, which go to stubs in `services/responses.py` that reply "not available yet" (S08 replaces them).
- `services/registration.py`: steps, validation, review, edit, STOP / START.
- `bot/keyboards.py`: builds button rows (blood types 4 + 4 + "I don't know"; areas from `areas.yaml`, 2 per row).
- `bot/templates.py`: `t(key, lang, **vars)` with English texts complete and Amharic placeholders marked `TODO(OQ-14)` that fall back to English.
- `adapters/local/console_messenger.py` (prints messages and buttons) and `tests/fakes/messenger.py` (`RecordingMessenger`).
- `adapters/telegram/client.py`: `TelegramMessenger(token)` using `requests` (`sendMessage`, `answerCallbackQuery`, contact keyboard), 10 s timeout, maps 403 "blocked" to `SendResult(blocked=True)`.
- `adapters/telegram/polling.py`: long polling `getUpdates` with offset stored in `var/telegram_offset.txt`; passes each update to the router; refuses to start if a webhook is set unless `--force-delete-webhook`.
- `bot/webhook.py`: FastAPI app `POST /` with secret header check (constant time) and Mangum `handler` (used on AWS in S18; tested locally with TestClient).
- CLI `fake-donor --chat-id N`.

## 3. Explicit exclusions

Request answers, slots, reconfirmation (S08); typed-reply interpretation (S09); setting the webhook on Telegram (S18).

## 4. Dependencies and prerequisites

S03 (areas). OQ-14 (Amharic texts can come later), OQ-21 (edit behaviour: guide's restart-from-name), OQ-05 (button labels follow the decision; placeholder "Under 45 kg" / "45 kg or more").

## 5. Components and modules

Router, registration service, templates, keyboards, messengers, polling runner, webhook app, ProcessedUpdates repository.

## 6. Files and folders

```
backend/app/bot/{router,keyboards,templates,webhook}.py
backend/app/services/{registration,responses}.py   (responses: stubs only)
backend/app/adapters/local/console_messenger.py
backend/app/adapters/telegram/{client,polling}.py
backend/app/cli.py (fake-donor)
tests/fakes/{messenger,donor_driver}.py
tests/unit/test_registration.py  tests/unit/test_router.py
tests/integration/test_webhook_app.py
tests/external/test_telegram_client.py   (marker external)
```

## 7. Implementation steps

1. Router: extract `update_id`; `if not repos.processed_updates.mark_if_new(update_id): return`. Note: marking before handling means a crash loses the update; accept this for MVP and log errors ([PROPOSED]; alternative is mark-after with idempotent handlers).
2. For `callback_query`: always `messenger.answer_callback(id)` first; derive `chat_id` from `callback_query.message.chat.id`; route by prefix.
3. For `message`: commands (case-insensitive `/start`, `start`, `/stop`, `stop`), contact, registration in progress, else free text.
4. Registration state machine per 03 §1 table: each handler validates input, sets the field, advances `registration_state`, saves the donor, sends the next question. Invalid input → `bad_input` template + repeat question.
5. Date parsing `DD/MM/YYYY` (also accept `D/M/YYYY` and `-` separators); reject future dates and impossible dates.
6. Phone: accept only `message.contact` where `contact.user_id == message.from.id`; normalise to E.164 (`+251...`).
7. Review: summary of all fields; `reg:confirm` → `opted_in=True`, `registration_state=done`, `registered` template; `reg:edit` → state `name`.
8. STOP: `opted_in=False`, `stopped` template (works in any state, even mid-registration). START for `done` donors: `opted_in=True`, `welcome_back`. START for new chats: create donor `tg-<chat_id>` at `consent`.
9. Unknown chat sending text (not `/start`): `not_registered` template.
10. Messengers and polling runner as in scope. Polling loop: `getUpdates(offset, timeout=25)`, process sequentially, write `offset = last_update_id + 1` after each update.
11. Webhook app with header check and Mangum handler.
12. `FakeDonorDriver` builds update dicts with increasing `update_id`; the CLI uses it in a read-eval loop.

## 8. Interfaces, contracts and data structures

- Callback formats: 05 §4.1 (`reg:` family).
- `handle_update(update: dict, deps: Deps) -> None`.
- `registration.start(chat_id, deps)`, `registration.handle(chat_id, deps, text=None, button=None, phone=None, from_user_id=None)`, `registration.opt_out(chat_id, deps)`, `registration.is_registering(chat_id, deps) -> bool`.
- Templates keys: 05 §4.2 registration keys plus `bad_input`, `not_registered`.

## 9. Acceptance criteria

1. Full registration through `FakeDonorDriver` produces a Donor with all fields, `opted_in=True`, `registration_state=done`, `consent_at` set.
2. Stopping halfway and sending another message resumes at the same step.
3. Invalid date repeats the date question; the state does not advance.
4. A contact shared from another user is rejected.
5. STOP at any point sets `opted_in=False`; START afterwards (for a done donor) sets it back without repeating the form.
6. The same `update_id` processed twice changes nothing the second time.
7. Webhook app returns 403 without the correct secret header and 200 with it.
8. Every button's callback data ≤ 64 bytes (tested for all keyboards).
9. Manual: registration works on a phone with a dev bot via polling.

## 10. Test scenarios

| Test | Scenario | Expected |
| --- | --- | --- |
| happy path | all steps | donor complete, 12 messages sent |
| resume | stop after gender, send text | blood type question re-sent |
| bad date | "31/02/2000" | bad_input + date question |
| future date | tomorrow | bad_input |
| foreign contact | contact.user_id ≠ from.id | rejected message, state unchanged |
| stop mid-form | /stop at weight | opted_in false, state kept |
| start after stop | done donor | opted_in true, welcome_back |
| duplicate update | same update twice | one effect |
| unknown callback | `xyz:1` | callback answered, nothing else |
| webhook secret | wrong / right | 403 / 200 |
| telegram client blocked | mocked 403 response | SendResult.blocked = True (unit test with a stubbed `requests` session) |

## 11. Commands

```bash
pytest tests/unit/test_registration.py tests/unit/test_router.py tests/integration/test_webhook_app.py -q
python -m app.cli fake-donor --chat-id 1001
# with a dev bot (MESSENGER=telegram, token in .env):
python -m app.adapters.telegram.polling
pytest -m external tests/external/test_telegram_client.py -q   # manual
```

## 12. Expected test results

Default suite passes; external test sends one message to the tester's chat when run manually.

## 13. Error handling and edge cases

Telegram API errors: logged, registration state still saved. Very long names (>80) rejected. Emoji in names rejected by the name rule. Messages without text (stickers, photos) → `bad_input` during registration, ignored otherwise. Edited messages (`edited_message`) ignored.

## 14. Security and safety

Never log names or phones (log `donor_id` and step). Secret comparison with `hmac.compare_digest`. Callback data never used to identify the donor. Consent text placeholder clearly marked until OQ-14 is answered.

## 15. Documentation updates

Template keys added → update 05 §4.2. Any change to step order → update 03 §1 and FR-REG-02 (requires approval).

## 16. Definition of Done

- [ ] Registration complete via fake driver and via dev bot (manual check noted in report)
- [ ] STOP / START, duplicates, webhook secret tested
- [ ] English templates complete; Amharic marked TODO(OQ-14)
- [ ] Common Definition of Done met
