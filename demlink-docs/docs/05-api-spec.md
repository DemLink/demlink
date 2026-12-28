# 05. API specifications and contracts

## 1. Conventions

- Base URL: local `http://localhost:8000`; AWS: the `StaffApiFunction` Function URL.
- JSON only; UTF-8; field names `snake_case`, identical to [04-database.md](04-database.md).
- Times: ISO 8601 with offset.
- Auth header: `Authorization: Bearer <Cognito ID token>` on AWS; locally with `AUTH_MODE=dev`, `X-Dev-User: <user_id>:<group>` (for example `alice:bank_staff`) ([PROPOSED] ADR-021).
- FastAPI publishes the live OpenAPI document at `/docs` and `/openapi.json`. This document is the contract; the OpenAPI output must match it.

### Error format

```json
{ "detail": "Human readable message", "code": "MACHINE_CODE" }
```

| HTTP | code | When |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | Body fails validation (FastAPI 422 is mapped to 400 with this code, [PROPOSED]) |
| 401 | `UNAUTHENTICATED` | Missing, invalid or expired token |
| 403 | `FORBIDDEN` | Role not allowed |
| 404 | `NOT_FOUND` | Unknown ID |
| 409 | `INVALID_STATE` | Action not allowed in the current status (for example approving a Recruiting request) |
| 409 | `CONFLICT` | Version conflict after one retry |
| 500 | `INTERNAL` | Unexpected error (details only in logs) |

## 2. Endpoint summary

| Method and path | Roles | Purpose | Status |
| --- | --- | --- | --- |
| GET /health | public | Liveness | [PROPOSED] |
| GET /me | any staff | Current user and groups | [PROPOSED] |
| POST /requests | bank, hospital | Create request | [APPROVED] |
| GET /requests | bank, hospital | List requests | [APPROVED] |
| GET /requests/{request_id} | bank, hospital | Request detail | [PROPOSED] |
| GET /requests/{request_id}/progress | bank, hospital | Progress, waves, decision log | [APPROVED] |
| GET /requests/{request_id}/proposed-wave | bank | First-wave proposal for urgent requests | [PROPOSED] DI-04 |
| POST /requests/{request_id}/approve | bank | Approve first wave | [APPROVED] |
| POST /requests/{request_id}/cancel | bank | Cancel | [APPROVED] |
| GET /unclear-replies | bank | Typed replies needing review | [APPROVED] |
| POST /contacts/{request_id}/{donor_id}/resolve | bank | Resolve an unclear reply | [APPROVED] |
| GET /requests/{request_id}/bookings | bank | Bookings to record | [PROPOSED] |
| POST /bookings/{booking_id}/outcome | bank | Record outcome | [APPROVED] |
| GET /campaigns | bank | Recommendations | [APPROVED] |
| POST /campaigns/generate | bank | Recompute recommendations now | [PROPOSED] |
| POST /campaigns/{rec_id}/decision | bank | Accept or reject | [APPROVED] |
| POST /campaigns/{rec_id}/result | bank | Record actual donations | [PROPOSED] (needed for FR-LOC-05) |
| GET /model/metrics | bank | Model versions and metrics | [APPROVED] |
| POST /model/retrain | bank | "Retrain now" (demo mode only) | [APPROVED] FR-LRN-05; endpoint [PROPOSED] |
| GET /reference/centres, /reference/areas | any staff | Dropdown data | [PROPOSED] |

## 3. Endpoint details

### POST /requests

Request:

```json
{
  "blood_type": "O-",
  "units_needed": 4,
  "deadline": "2026-12-23T09:00:00+03:00",
  "centre_id": "bole_centre",
  "urgency": "urgent"
}
```

Validation: `blood_type` in the 8 types; `units_needed` 1..20; `deadline` at least 1 hour in the future ([PROPOSED]); `centre_id` exists; `urgency` in enum.

Response `201`:

```json
{
  "request_id": "r-1a2b3c4d",
  "status": "AwaitingApproval",
  "blood_type": "O-",
  "accepted_donor_types": ["O-"],
  "units_needed": 4,
  "urgency": "urgent",
  "buffer_factor": 2.0,
  "confirm_target": 8,
  "deadline": "2026-12-23T09:00:00+03:00",
  "centre_id": "bole_centre",
  "current_wave": 0,
  "units_donated": 0,
  "created_at": "2026-12-22T20:00:00+03:00"
}
```

Side effects: normal requests: status `Recruiting`, `AgentTrigger.trigger(step=check)`. Urgent: status `AwaitingApproval`, `AgentTrigger.trigger(step=propose)`.

### GET /requests

Query: `status` (optional, repeatable), `limit` (default 50). Response `200`: `{"items": [RequestSummary...]}` sorted by `created_at` descending, where RequestSummary = the fields above plus `confirmed`, `standby`.

### GET /requests/{id}/progress

```json
{
  "request_id": "r-1a2b3c4d",
  "status": "Recruiting",
  "confirm_target": 8,
  "confirmed": 3,
  "standby": 0,
  "pending": 9,
  "declined": 2,
  "unclear": 1,
  "current_wave": 2,
  "deadline": "2026-12-23T09:00:00+03:00",
  "waves": [
    {"wave_number": 1, "sent_at": "2026-12-22T20:05:00+03:00", "size": 7, "exploit": 6, "explore": 1, "expected": 4.3}
  ],
  "decisions": [
    {"decided_at": "...", "step": "check", "action": "send_wave", "reason": "missing=5, expected from wave=5.1", "explanation": "Sent 9 more O- donors because 5 confirmations are still missing."}
  ],
  "model_version": "showup-2026-12-20"
}
```

### GET /requests/{id}/proposed-wave

```json
{
  "request_id": "r-1a2b3c4d",
  "donors": [
    {"donor_id": "tg-512345678", "display_name": "Abebe K.", "area_id": "bole", "score": 0.82, "kind": "exploit",
     "top_reasons": ["lives 2 km away", "came to 3 of 3 past requests"]}
  ],
  "expected_total": 8.1
}
```

`display_name` = first name and initial, shown only to bank_staff ([PROPOSED]).

### POST /requests/{id}/approve

Body: `{}`. Allowed only in `AwaitingApproval` → else `409 INVALID_STATE`. Response `200`: request. Side effect: status `Recruiting`, `approved_by`/`approved_at` set, `AgentTrigger.trigger(step=check)`. The agent sends the stored `proposed_wave` (re-checking eligibility).

### POST /requests/{id}/cancel

Body: `{"reason": "optional text"}`. Allowed in any non-terminal status. Side effects: status `Cancelled`; pending scheduled wake-ups cancelled; donors with bookings receive a cancellation message ([PROPOSED]).

### GET /unclear-replies

Response: `{"items": [{"request_id", "donor_id", "display_name", "reply_text", "interpretation", "answered_at"}]}`.

### POST /contacts/{request_id}/{donor_id}/resolve

Body: `{"intent": "yes" | "no"}`. Sets intent, `answer_source=staff`, `needs_staff_review=false`. For `yes`, the donor receives slot buttons. `404` if the contact does not exist; `409` if it is not awaiting review.

### GET /requests/{id}/bookings

`{"items": [{"booking_id", "donor_id", "display_name", "slot_time", "status", "role"}]}`.

### POST /bookings/{booking_id}/outcome

Body: `{"outcome": "donated" | "deferred" | "no_show"}`. Allowed when status is `booked` or `reconfirmed`; otherwise `409`. Side effects listed in [03 §7](03-data-flows.md#7-outcome-recording).

### GET /campaigns

Query: `week` (default current and next), `status`. Response:

```json
{"items": [{
  "rec_id": "c-2027-W02-O--yeka",
  "week": "2027-W02",
  "blood_type": "O-",
  "area_id": "yeka",
  "suggested_date": "2027-01-09",
  "suggested_time": "09:00",
  "location": null,
  "donors_registered": 41,
  "expected_donors": 13.6,
  "rule_score": 0.78,
  "method": "m2_model",
  "factors": {"donor_supply": {"value": 41, "normalized": 1.0, "weight": 0.35, "contribution": 0.35}},
  "reason": "41 O- donors live in Yeka. About 14 are expected to come on Saturday morning. Main reasons: weekend campaigns bring more donors; 41 donors there may donate now.",
  "status": "proposed"
}]}
```

The newest campaign model makes every recommendation (`method` = `m2_model`). `rule_score` and `factors` are for comparison only.

### POST /campaigns/generate

Body (optional): `{"week": "2027-W02"}`, default next week. Returns the same list. Without a trained campaign model: `409` with `{"detail": "No campaign model is trained yet", "code": "INVALID_STATE"}`. Saved recommendations then stay unchanged, and the rules do not step in.

### POST /campaigns/{rec_id}/decision

Body: `{"decision": "accept" | "reject", "location": "optional venue"}`. Only for `bank_staff`, and only while `proposed`; otherwise `409`. Stores `decided_by` and `decided_at`.

### POST /campaigns/{rec_id}/result

Body: `{"actual_donations": 12}`. Allowed only when `accepted`; sets status `done` and creates a Campaigns history row.

### GET /model/metrics

```json
{
  "showup": {"current_version": "showup-2026-12-20", "trained_at": "...", "test_auc": 0.76,
             "baseline_auc": 0.61, "top10_model": 4.1, "top10_baseline": 2.6,
             "history": [{"version": "...", "test_auc": 0.71}]},
  "campaign": {"current_version": "campaign-2026-12-20", "mae": 2.3, "rule_top1_hit": 0.45, "model_top1_hit": 0.62},
  "learned_buffer": {"bole_centre": {"normal": 1.6, "urgent": 1.9}}
}
```

### POST /model/retrain

Only when `DEMO_MODE=true`; otherwise `403`. Runs the learning job synchronously locally, or invokes the learning Lambda asynchronously on AWS. Response `202 {"started": true}`.

## 4. Telegram contracts

### 4.1 Callback data formats (max 64 bytes) [PROPOSED; prefixes follow the guide]

| Prefix | Format | Example | Meaning |
| --- | --- | --- | --- |
| `reg:` | `reg:agree`, `reg:lang:<en|am>`, `reg:gender:<male|female>`, `reg:bt:<type|unknown>`, `reg:w:<band>`, `reg:ld:<band>`, `reg:area:<area_id>`, `reg:confirm`, `reg:edit` | `reg:bt:O-` | Registration |
| `ans:` | `ans:yes:<request_id>`, `ans:no:<request_id>` | `ans:yes:r-1a2b3c4d` | Answer to a request (guide used `yes:` / `no:`) |
| `slot:` | `slot:<request_id>:<HHMM>` | `slot:r-1a2b3c4d:0800` | Slot choice |
| `rc:` | `rc:yes:<request_id>`, `rc:no:<request_id>` | `rc:yes:r-1a2b3c4d` | Reconfirmation; the donor comes from the chat, so request ID + donor gives the booking ID `b-<request_id>-<donor_id>` |

The router always re-derives the donor from the chat ID; callback data is never trusted to identify the donor.

### 4.2 Outgoing messages

| Template key | When | Buttons |
| --- | --- | --- |
| `consent`, `ask_language`, `ask_name`, ... `review`, `registered` | Registration | Per step |
| `request_invite` | Wave message: blood type, centre, deadline | Yes / No |
| `ask_slot` | After Yes | Slot buttons from `centres.yaml` |
| `slot_confirmed` | After slot | - |
| `standby_notice` | Yes after target reached | - |
| `reconfirm` | Evening before | Yes / No |
| `promoted` | Standby promoted to primary | Slot buttons or confirmed slot |
| `request_closed` | Late answer | - |
| `request_cancelled` | Staff cancelled | - |
| `stopped`, `welcome_back`, `not_registered`, `bad_input` | Misc | - |

All texts in `bot/templates.py` keyed by `(key, language)`; Amharic texts [OPEN] OQ-14 (to be written and reviewed by a fluent speaker).

### 4.3 Webhook endpoint

`POST /` on the bot function. Header `X-Telegram-Bot-Api-Secret-Token` must equal the secret; otherwise `403`. Always `200 {"ok": true}` after processing or after a logged handled error.

## 5. Internal contracts (ports and services)

Signatures are Python with type hints. Implementations must follow them exactly. Models are defined in `domain/models.py` with fields as in [04-database.md](04-database.md).

### 5.1 Repositories (`ports/repositories.py`)

```python
class DonorRepository(Protocol):
    def get(self, donor_id: str) -> Donor | None: ...
    def get_by_chat(self, chat_id: int) -> Donor | None: ...       # uses tg-<chat_id>
    def put(self, donor: Donor) -> None: ...
    def list_opted_in(self, blood_types: set[str] | None = None) -> list[Donor]: ...
    def list_all(self) -> list[Donor]: ...

class RequestRepository(Protocol):
    def get(self, request_id: str) -> BloodRequest | None: ...
    def create(self, req: BloodRequest) -> None: ...               # fails if exists
    def update(self, req: BloodRequest, expected_version: int) -> BloodRequest: ...
        # raises VersionConflict; returns the saved request with version+1
    def list(self, statuses: set[str] | None = None, limit: int = 50) -> list[BloodRequest]: ...

class ContactRepository(Protocol):
    def get(self, request_id: str, donor_id: str) -> Contact | None: ...
    def create(self, contact: Contact) -> bool: ...                # False if exists (no overwrite)
    def put(self, contact: Contact) -> None: ...
    def for_request(self, request_id: str) -> list[Contact]: ...
    def open_for_donor(self, donor_id: str) -> list[Contact]: ...  # newest first
    def needing_review(self) -> list[Contact]: ...
    def all_finished(self) -> list[Contact]: ...                   # for training export

class BookingRepository(Protocol):
    def get(self, booking_id: str) -> Booking | None: ...
    def create(self, booking: Booking) -> bool: ...
    def put(self, booking: Booking) -> None: ...
    def for_request(self, request_id: str) -> list[Booking]: ...
    def all(self) -> list[Booking]: ...

class DecisionRepository(Protocol):
    def add(self, decision: AgentDecision) -> None: ...
    def for_request(self, request_id: str) -> list[AgentDecision]: ...

class ProcessedUpdateRepository(Protocol):
    def mark_if_new(self, update_id: int) -> bool: ...             # True if newly marked

class CampaignRecommendationRepository(Protocol):
    def put(self, rec: CampaignRecommendation) -> None: ...
    def get(self, rec_id: str) -> CampaignRecommendation | None: ...
    def list(self, week: str | None = None, status: str | None = None) -> list[CampaignRecommendation]: ...

class CampaignHistoryRepository(Protocol):
    def add(self, campaign: Campaign) -> None: ...
    def all(self) -> list[Campaign]: ...

class ForecastRepository(Protocol):
    def put(self, f: DemandForecast) -> None: ...
    def list(self, blood_type: str | None = None) -> list[DemandForecast]: ...

@dataclass
class Repositories:
    donors: DonorRepository
    requests: RequestRepository
    contacts: ContactRepository
    bookings: BookingRepository
    decisions: DecisionRepository
    processed_updates: ProcessedUpdateRepository
    recommendations: CampaignRecommendationRepository
    campaigns: CampaignHistoryRepository
    forecasts: ForecastRepository
```

### 5.2 Other ports

```python
class Button(BaseModel):
    label: str
    data: str                       # callback data, <= 64 bytes (validated)

class SendResult(BaseModel):
    ok: bool
    blocked: bool = False           # Telegram 403 "bot was blocked by the user"
    error: str | None = None

class Messenger(Protocol):
    def send_text(self, chat_id: int, text: str, buttons: list[list[Button]] | None = None) -> SendResult: ...
    def request_contact(self, chat_id: int, text: str) -> SendResult: ...
    def answer_callback(self, callback_id: str) -> None: ...

class Scheduler(Protocol):
    def schedule(self, job: WakeUp, at: datetime) -> str: ...      # returns schedule name; idempotent by name
    def cancel_for_request(self, request_id: str) -> int: ...

class WakeUp(BaseModel):
    request_id: str
    step: Literal["propose", "check", "reconfirm", "reconfirm_timeout", "promote"]
    token: str                      # deterministic: f"{request_id}:{step}:{epoch_minute}"

class LLMClient(Protocol):
    def complete_json(self, system: str, user: str, max_tokens: int = 200) -> str: ...
        # raises LLMError on any provider failure

class ModelStore(Protocol):
    def load(self, kind: Literal["showup", "campaign"]) -> dict | None: ...
    def save(self, kind: Literal["showup", "campaign"], model: dict) -> str: ...   # returns version
    def history(self, kind: str) -> list[dict]: ...                # metrics per version

class Clock(Protocol):
    def now(self) -> datetime: ...                                 # timezone-aware UTC

class Authenticator(Protocol):
    def authenticate(self, headers: Mapping[str, str]) -> StaffUser: ...   # raises Unauthenticated

class StaffUser(BaseModel):
    user_id: str
    groups: list[str]

class AgentTrigger(Protocol):
    def trigger(self, job: WakeUp) -> None: ...                    # fire-and-forget; must not raise on success path

class SecretProvider(Protocol):
    def get(self, name: str) -> str: ...                           # e.g. "telegram_token", "telegram_secret"
```

### 5.3 Rules and ML

```python
# rules.py
def is_potential_donor(donor: Donor, req: BloodRequest, now: datetime,
                       contacted_for_request: set[str]) -> tuple[bool, str]: ...
    # reason codes: "ok", "not_opted_in", "unreachable", "not_registered", "blood_type",
    # "age", "weight", "interval", "interval_self_reported", "cooldown", "already_contacted",
    # "active_booking", "area"

def find_potential_donors(repos: Repositories, req: BloodRequest, now: datetime,
                          area_ids: set[str] | None) -> list[Donor]: ...

def confirm_target(units_needed: int, buffer_factor: float) -> int: ...   # ceil

# services/compatibility.py
def accepted_donor_types(request_blood_type: str, policy: str = "exact") -> list[str]: ...
    # policy "exact" [APPROVED behaviour]; "red_cell_compatible" [OPEN] OQ-06

# ml/features.py
def showup_features(donor: Donor, req: BloodRequest, now: datetime,
                    history: DonorHistory, areas: AreaMap) -> dict[str, float]: ...

# ml/predict.py
def show_up_score(features: dict[str, float], model: dict | None) -> tuple[float, str]: ...
    # returns (score, model_version); baseline when model is None
def top_reasons(features: dict[str, float], model: dict | None, k: int = 2) -> list[str]: ...
```

### 5.4 Services

```python
# services/ranking.py
class RankedDonor(BaseModel):
    donor: Donor
    score: float
    model_version: str
    features: dict[str, float]
    reasons: list[str]

def rank_donors(candidates: list[Donor], req: BloodRequest, ctx: RankContext) -> list[RankedDonor]: ...
    # sorted by score desc, ties by donor_id asc (deterministic)

# services/waves.py
class WavePick(BaseModel):
    ranked: RankedDonor
    kind: Literal["exploit", "explore"]

def choose_wave(ranked: list[RankedDonor], effective_missing: float, cfg: WaveConfig,
                urgent: bool, rng: random.Random) -> list[WavePick]: ...

def effective_missing(confirm_target: int, confirmed: int, pending: list[Contact],
                      subtract_pending: bool) -> float: ...

# services/recruitment.py
def create_request(cmd: CreateRequest, user: StaffUser, deps: Deps) -> BloodRequest: ...
def approve_request(request_id: str, user: StaffUser, deps: Deps) -> BloodRequest: ...
def cancel_request(request_id: str, user: StaffUser, reason: str | None, deps: Deps) -> BloodRequest: ...
def progress(request_id: str, deps: Deps) -> Progress: ...

# services/booking.py
def assign_roles(request_id: str, deps: Deps) -> RoleAssignment: ...
def book_slot(contact: Contact, deps: Deps) -> Booking | None: ...
def promote_standby(request_id: str, deps: Deps) -> Contact | None: ...
def record_outcome(booking_id: str, outcome: str, user: StaffUser, deps: Deps) -> Booking: ...

# services/responses.py
def handle_button(chat_id: int, data: str, deps: Deps) -> None: ...
def handle_typed(chat_id: int, text: str, deps: Deps) -> None: ...
def resolve_unclear(request_id: str, donor_id: str, intent: str, user: StaffUser, deps: Deps) -> Contact: ...

# services/interpretation.py
def interpret(text: str, ctx: InterpretationContext, llm: LLMClient) -> Interpretation: ...

# services/campaigns.py
def recommend(week: str, deps: Deps, top_n: int = 3) -> list[CampaignRecommendation]: ...

# agent/run.py
def wake_up(job: WakeUp, deps: Deps) -> None: ...
def handler(event: dict, context) -> dict: ...                     # Lambda entry
```

`Deps` is a dataclass built by `container.py` holding `repos`, `messenger`, `scheduler`, `agent_trigger`, `llm`, `model_store`, `clock`, `secrets`, `config`, `areas`, `centres`.

## 6. Additions while building

| Endpoint or field | Meaning |
| --- | --- |
| `POST /requests/{id}/close` | Bank staff close a request after the deadline, once all outcomes are recorded (OQ-19) |
| `cooldown_override` in `POST /requests` | Only for bank staff (OQ-17) |
| `reason` in `POST /requests/{id}/cancel` | Stored as `cancel_reason` |
| `now` in `GET /health` | The clock of the server. The dashboard needs it when the demo clock runs faster |
| `POST /model/retrain` | Uses the port `LearningTrigger`: in the same process locally, the learning function on AWS |

In `GET /model/metrics`, `promoted` of a campaign version says only whether it passed the comparison with the simpler methods. The newest one is used either way. `campaign` is null when none was trained.

`ModelStore` also has `rollback(kind)` and the parameter `make_current`, and it keeps the kinds `buffer` and `report`. `Deps` also holds `campaign_rules`, `learning_trigger` and `new_id`.

On AWS the application itself answers CORS. The Function URL has no CORS settings, because two answers to the same question break browsers. Staff are identified by their Cognito user name (a random ID), so no email address is stored with requests.
