# S06. Staff API core

**Read first**: [05-api-spec](../05-api-spec.md) §1 to §3, [03-data-flows](../03-data-flows.md) §2 (state transitions), [08-security-safety](../08-security-safety.md) §3, ADR-005, ADR-021.

## 1. Objective and expected outcome

Create the FastAPI application with authentication (DevAuth locally; Cognito interface ready), error mapping, request creation, listing, detail, cancel, approve (status change and agent trigger only), basic progress, reference data and health endpoints. When done, staff actions can be performed with HTTP calls locally and FastAPI's `/docs` shows the contract.

## 2. Scope

- `api/main.py` (app, routers, exception handlers, Mangum `handler`), `api/deps.py` (builds `Deps` once, `current_user`, role checks), `api/schemas.py` (request and response models), `api/auth.py` (uses the Authenticator port).
- `adapters/local/dev_auth.py` (`X-Dev-User: user_id:group[,group]`).
- `services/recruitment.py`: `create_request`, `approve_request`, `cancel_request`, `get_request`, `list_requests`, `progress` (counts only; waves and decisions are filled in S11).
- Endpoints: `GET /health`, `GET /me`, `POST /requests`, `GET /requests`, `GET /requests/{id}`, `GET /requests/{id}/progress`, `POST /requests/{id}/approve`, `POST /requests/{id}/cancel`, `GET /reference/centres`, `GET /reference/areas`.
- CORS middleware allowing `http://localhost:5173` locally.

## 3. Explicit exclusions

Proposed-wave endpoint, unclear replies, bookings and outcomes, campaigns, model endpoints (later slices). Cognito adapter implementation (S18). The agent itself (S11): approve only calls `AgentTrigger`.

## 4. Dependencies and prerequisites

S02, S03. Decisions: OQ-02 (hospital role; implement both groups as in 05 unless dropped), OQ-11 (centres; placeholders allowed).

## 5. Components and modules

Staff API, recruitment service, DevAuth, AgentTrigger (local).

## 6. Files and folders

```
backend/app/api/{main,deps,schemas,auth}.py
backend/app/adapters/local/dev_auth.py
backend/app/services/recruitment.py
tests/integration/test_api_requests.py  tests/unit/test_recruitment.py
```

## 7. Implementation steps

1. Build `Deps` once at import time via `container.build_deps(Settings())`; allow tests to override with a FastAPI dependency override.
2. `current_user` reads headers and calls `deps.authenticator.authenticate(headers)`; `require_groups(*groups)` raises `Forbidden`.
3. Exception handlers: map domain errors to 05 §1 codes; map FastAPI validation errors to `400 VALIDATION_ERROR`.
4. `create_request`: validate centre exists, deadline ≥ now + 1 h, compute `buffer_factor = buffer_factor_for(urgency, centre_id)` (learned buffer comes in S15), `confirm_target`, `accepted_donor_types = accepted_donor_types(blood_type)`, `status` (AwaitingApproval for urgent, Recruiting for normal), `request_id = "r-" + 8 hex`, `version=0`; save; trigger agent (`propose` or `check`).
5. `approve_request`: only bank_staff; only from AwaitingApproval (else `InvalidState`); set Recruiting, `approved_by`, `approved_at`; update with version; trigger `check`.
6. `cancel_request`: only bank_staff; any non-terminal; set Cancelled, audit fields; `scheduler.cancel_for_request`. Cancellation messages to booked donors are added in S08 (leave a TODO hook `on_request_cancelled`).
7. `progress`: counts from contacts (`confirmed` = role primary with slot; `standby`; `pending` = intent none and delivery sent; `declined`; `unclear`) plus empty `waves` and `decisions` lists.
8. Response models never include `phone`, `telegram_chat_id` or `full_name`.

## 8. Interfaces, contracts and data structures

Exactly 05 §2 and §3 for the listed endpoints. `AgentTrigger.trigger(WakeUp(request_id, step, token))` where token = `f"{request_id}:{step}:{epoch_minute(now)}"`.

Role table for this slice:

| Endpoint | bank_staff | hospital_staff |
| --- | --- | --- |
| POST /requests, GET /requests, GET /requests/{id}, GET progress | yes | yes |
| POST approve, POST cancel | yes | no (403) |
| GET /me, reference | yes | yes |

## 9. Acceptance criteria

1. All endpoints listed respond as in 05 (status codes, fields).
2. Urgent request → AwaitingApproval and one `propose` job queued; normal → Recruiting and one `check` job queued.
3. Approve twice → second returns 409 INVALID_STATE.
4. Hospital user approving → 403.
5. No header → 401 (dev auth); `AUTH_MODE=dev` impossible outside `STAGE=local`.
6. Validation errors → 400 with `code`.
7. OpenAPI at `/docs` lists the endpoints with the schemas.

## 10. Test scenarios

| Test | Expected |
| --- | --- |
| create urgent | 201, AwaitingApproval, target 8 for 4 units, job queued |
| create normal | 201, Recruiting, target 6 for 4 units |
| deadline in past | 400 |
| unknown centre | 400 |
| units 0 / 21 | 400 |
| list filter status | only matching |
| approve wrong state | 409 |
| approve hospital | 403 |
| cancel completed | 409 |
| cancel cancels jobs | scheduler has no pending jobs for request |
| no auth | 401 |
| response has no phone | field absent |
| version conflict path | simulate concurrent update → 409 CONFLICT after one retry |

## 11. Commands

```bash
uvicorn app.api.main:app --reload --port 8000
curl -s -X POST localhost:8000/requests -H "X-Dev-User: alice:bank_staff" -H "Content-Type: application/json" \
  -d '{"blood_type":"O-","units_needed":4,"deadline":"2026-12-30T09:00:00+03:00","centre_id":"bole_centre","urgency":"urgent"}'
pytest tests/integration/test_api_requests.py tests/unit/test_recruitment.py -q
```

## 12. Expected test results

All pass.

## 13. Error handling and edge cases

Malformed JSON → 400; unknown fields in body → ignored (Pydantic default) or rejected ([PROPOSED] reject with `extra="forbid"`); concurrent approve and cancel → version conflict handled; deadline exactly now + 1 h allowed.

## 14. Security and safety

DevAuth only when `STAGE=local`; CORS limited; no personal fields in responses; audit fields set from the authenticated user, never from the body.

## 15. Documentation updates

If any response field differs from 05, update 05 in the same change (with approval).

## 16. Definition of Done

- [ ] Endpoints, auth, roles, error mapping implemented
- [ ] Agent trigger called with correct steps
- [ ] Tests pass
- [ ] Common Definition of Done met
