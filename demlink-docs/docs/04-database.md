# 04. Database design and data dictionary

## 1. Overview

The logical data model has six tables approved in the PDF guide plus two tables and some fields proposed here. Each table is accessed only through the Repositories port. On AWS each table is a DynamoDB table. Locally each is a table in one SQLite file, with key columns and the full item as a JSON document ([PROPOSED] ADR-017).

| Table | Key | Status |
| --- | --- | --- |
| Donors | `donor_id` | [APPROVED] |
| Requests | `request_id` | [APPROVED] |
| Contacts | `request_id` + `donor_id` | [APPROVED] |
| Bookings | `booking_id` | [APPROVED] |
| CampaignRecommendations | `rec_id` | [APPROVED] |
| DemandForecasts | `blood_type` + `week` + `centre_id` | [APPROVED]; the centre was added because each centre has its own forecast |
| AgentDecisions | `request_id` + `decided_at` | [PROPOSED] (DI-02): the guide's decision log needs a home |
| ProcessedUpdates | `update_id` | [PROPOSED] (DI-02): needed for Telegram idempotency |
| Campaigns (history of held campaigns, simulated) | `campaign_id` | [PROPOSED] (DI-10): needed to train the campaign model; could be merged into CampaignRecommendations |
| LocalScheduledJobs | `job_id` | [PROPOSED], local adapter only |

Reference data (not tables): `config/areas.yaml`, `config/centres.yaml`.

## 2. Entity relationship diagram

```mermaid
erDiagram
  DONOR ||--o{ CONTACT : "is contacted in"
  BLOOD_REQUEST ||--o{ CONTACT : "contacts"
  CONTACT ||--o| BOOKING : "may produce"
  DONOR ||--o{ BOOKING : "has"
  BLOOD_REQUEST ||--o{ BOOKING : "has"
  BLOOD_REQUEST ||--o{ AGENT_DECISION : "logs"
  CAMPAIGN_RECOMMENDATION }o--|| AREA : "targets"
  DONOR }o--|| AREA : "lives in"
  DEMAND_FORECAST }o--|| CENTRE : "for"
  BLOOD_REQUEST }o--|| CENTRE : "at"
  DONOR {
    string donor_id PK
    int telegram_chat_id
    bool opted_in
    string consent_at
    string full_name
    string gender
    string blood_type
    string date_of_birth
    string weight_band
    string last_donation_band
    string last_donation_date
    string area_id FK
    string phone
    string language
    string registration_state
    string last_contacted_at
  }
  BLOOD_REQUEST {
    string request_id PK
    string requester
    string centre_id FK
    string blood_type
    int units_needed
    string urgency
    float buffer_factor
    int confirm_target
    string deadline
    string status
    int current_wave
    int units_donated
    int version
  }
  CONTACT {
    string request_id PK
    string donor_id PK
    int wave_number
    string wave_slot_kind
    string sent_at
    string delivery_status
    string answer_source
    string reply_text
    string intent
    string chosen_slot
    string role
    float show_up_score
  }
  BOOKING {
    string booking_id PK
    string donor_id FK
    string request_id FK
    string slot_time
    string status
  }
  AGENT_DECISION {
    string request_id PK
    string decided_at PK
    string step
    string action
    string reason
    string explanation
  }
  CAMPAIGN_RECOMMENDATION {
    string rec_id PK
    string blood_type
    string area_id FK
    string suggested_date
    string suggested_time
    string location
    int donors_registered
    float expected_donors
    float rule_score
    string method
    string reason
    string status
    int actual_donations
  }
  DEMAND_FORECAST {
    string blood_type PK
    string week PK
    string centre_id
    float predicted_units
    int actual_units
    string model_version
  }
  AREA {
    string area_id PK
    string name
    float x_km
    float y_km
  }
  CENTRE {
    string centre_id PK
    string name
    string area_id
  }
```

*Source: [`diagrams/04-erd.mmd`](diagrams/04-erd.mmd)*

## 3. Enumerations

| Enum | Values |
| --- | --- |
| BloodType | `A+`, `A-`, `B+`, `B-`, `AB+`, `AB-`, `O+`, `O-`, `unknown` (donors only) |
| Gender | `male`, `female` |
| Language | `en`, `am` |
| WeightBand | `under_45`, `45_or_more` |
| LastDonationBand | `never`, `under_3_months`, `3_to_6_months`, `over_6_months` |
| RegistrationState | `consent`, `language`, `name`, `gender`, `blood_type`, `dob`, `weight`, `last_donation`, `area`, `phone`, `review`, `done` |
| Urgency | `normal`, `urgent` |
| RequestStatus | `Created`, `AwaitingApproval`, `Recruiting`, `Escalated`, `Booked`, `Completed`, `Cancelled` |
| Intent | `none`, `yes`, `no`, `later`, `unclear` |
| AnswerSource | `button`, `typed`, `staff` (staff resolution, [PROPOSED]) |
| ContactRole | `none`, `primary`, `standby` |
| DeliveryStatus | `sent`, `failed` ([PROPOSED]) |
| WaveSlotKind | `exploit`, `explore` ([PROPOSED]) |
| BookingStatus | `booked`, `reconfirmed`, `cancelled`, `donated`, `deferred`, `no_show` (the guide wrote "no-show"; `no_show` is used in code) |
| RecommendationStatus | `proposed`, `accepted`, `rejected`, `done` |
| RecommendationMethod | `rule`, `m1_showup_sum`, `m2_model` ([PROPOSED]) |
| AgentStep | `propose`, `check`, `reconfirm`, `reconfirm_timeout`, `promote` |

## 4. Data dictionary

Type notation: `str`, `int`, `float`, `bool`, `date` (ISO `YYYY-MM-DD`), `datetime` (ISO 8601 with offset), `list`, `dict`. "Req" = required.

### 4.1 Donors

| Field | Type | Req | Description | Source / rules | Status |
| --- | --- | --- | --- | --- | --- |
| donor_id | str | yes | `tg-<telegram_chat_id>` | Deterministic, so lookup by chat needs no scan | [PROPOSED] (guide used `d-<chat_id>` plus a scan; DI-01) |
| telegram_chat_id | int | yes | Telegram chat ID | From update | [APPROVED] |
| opted_in | bool | yes | Consent to be contacted is active | True only after review Confirm; false after STOP | [APPROVED] |
| consent_at | datetime | after consent | Time of "I agree" | | [APPROVED] |
| full_name | str | after step | Donor name | Never logged | [APPROVED] |
| gender | Gender | after step | | | [APPROVED] |
| blood_type | BloodType | after step | `unknown` never matches a request | | [APPROVED] |
| date_of_birth | date | after step | | | [APPROVED] |
| weight_band | WeightBand | after step | | | [APPROVED] |
| last_donation_band | LastDonationBand | after step | Self-reported at registration | | [APPROVED] |
| last_donation_band_at | datetime | after step | When the band was reported (bands age over time) | | [PROPOSED] DI-07 |
| last_donation_date | date | no | Set when staff record `donated` | Overrides the band | [APPROVED] |
| past_donations | int | no (default 0) | Donations recorded in DemLink (simulator seeds history) | | [PROPOSED] (feature source) |
| area_id | str | after step | Key from `areas.yaml` | Guide field `area` renamed for clarity | [PROPOSED] rename |
| phone | str | after step | E.164 | Never logged | [APPROVED] |
| language | Language | after step | | | [APPROVED] |
| registration_state | RegistrationState | yes | | | [APPROVED] |
| last_contacted_at | datetime | no | Last request message sent | Used for cooldown | [APPROVED] |
| reachable | bool | no (default true) | False after Telegram says the bot was blocked | | [PROPOSED] DI-11 |
| created_at, updated_at | datetime | yes | | | [PROPOSED] |

The guide also listed `reply_history` on Donors; history is derivable from Contacts, so it is kept on Contacts instead ([PROPOSED]).

Example:

```json
{
  "donor_id": "tg-512345678",
  "telegram_chat_id": 512345678,
  "opted_in": true,
  "consent_at": "2026-12-01T10:15:00+03:00",
  "full_name": "Simulated Donor 0001",
  "gender": "male",
  "blood_type": "O-",
  "date_of_birth": "1999-04-12",
  "weight_band": "45_or_more",
  "last_donation_band": "3_to_6_months",
  "last_donation_band_at": "2026-12-01T10:18:00+03:00",
  "last_donation_date": null,
  "past_donations": 2,
  "area_id": "bole",
  "phone": "+251900000001",
  "language": "am",
  "registration_state": "done",
  "last_contacted_at": null,
  "reachable": true,
  "created_at": "2026-12-01T10:15:00+03:00",
  "updated_at": "2026-12-01T10:19:00+03:00"
}
```

### 4.2 Requests (BloodRequest)

| Field | Type | Req | Description | Status |
| --- | --- | --- | --- | --- |
| request_id | str | yes | `r-<8 hex>` | [APPROVED] |
| requester | str | yes | Staff user ID (Cognito `sub` or dev user) | [APPROVED] |
| centre_id | str | yes | Key from `centres.yaml` (guide: `centre` as a name) | [PROPOSED] rename |
| blood_type | BloodType (not `unknown`) | yes | Needed type | [APPROVED] |
| accepted_donor_types | list[BloodType] | yes | Donor types allowed; default `[blood_type]` | [PROPOSED] (OQ-06) |
| units_needed | int 1..20 | yes | | [APPROVED] (upper bound [PROPOSED]) |
| urgency | Urgency | yes | | [APPROVED] |
| buffer_factor | float | yes | Copied from config or learned buffer at creation | [APPROVED] |
| confirm_target | int | yes | `ceil(units_needed × buffer_factor)` | [APPROVED] |
| deadline | datetime | yes | Must be in the future at creation | [APPROVED] |
| status | RequestStatus | yes | | [APPROVED] |
| current_wave | int | yes | 0 before any wave | [APPROVED] |
| search_radius_level | int | yes | 0 = own and adjacent areas; increases when widening | [PROPOSED] (OQ-09) |
| proposed_wave | list[dict] | no | For AwaitingApproval: `{donor_id, score, kind}` | [PROPOSED] DI-04 |
| units_donated | int | yes | Count of `donated` bookings | [APPROVED] |
| approved_by, approved_at, cancelled_by, cancelled_at | str / datetime | no | Audit | [PROPOSED] |
| version | int | yes | Optimistic locking; incremented on each write | [PROPOSED] |
| created_at, updated_at | datetime | yes | | [PROPOSED] |

### 4.3 Contacts

| Field | Type | Req | Description | Status |
| --- | --- | --- | --- | --- |
| request_id | str | yes | Key part 1 | [APPROVED] |
| donor_id | str | yes | Key part 2 | [APPROVED] |
| wave_number | int | yes | | [APPROVED] |
| wave_slot_kind | WaveSlotKind | yes | exploit or explore | [PROPOSED] |
| sent_at | datetime | yes | | [APPROVED] |
| delivery_status | DeliveryStatus | yes | | [PROPOSED] |
| show_up_score | float | yes | Score at selection time | [APPROVED] |
| model_version | str | yes | `baseline` or model version | [PROPOSED] |
| features | dict | yes | Feature values used for scoring (for training without leakage) | [PROPOSED] |
| answer_source | AnswerSource | no | | [APPROVED] |
| reply_text | str | no | Typed text (kept for staff review) | [APPROVED] |
| intent | Intent | yes | default `none` | [APPROVED] |
| interpretation | dict | no | Validated LLM output (see 06 §4) | [PROPOSED] |
| needs_staff_review | bool | yes | True for unclear typed replies | [PROPOSED] |
| preferred_time_note | str | no | e.g. "after 14:00" | [PROPOSED] |
| chosen_slot | datetime | no | | [APPROVED] |
| role | ContactRole | yes | default `none` | [APPROVED] |
| answered_at | datetime | no | | [PROPOSED] |
| reply_history | list[dict] | yes | `{at, source, intent, text}` | [APPROVED] (moved from Donors) |

### 4.4 Bookings

| Field | Type | Req | Description | Status |
| --- | --- | --- | --- | --- |
| booking_id | str | yes | `b-<request_id>-<donor_id>` (deterministic, prevents double booking) | [PROPOSED] format |
| donor_id, request_id | str | yes | | [APPROVED] |
| slot_time | datetime | yes | | [APPROVED] |
| status | BookingStatus | yes | | [APPROVED] |
| outcome_recorded_by, outcome_recorded_at | str / datetime | no | | [PROPOSED] |
| created_at, updated_at | datetime | yes | | [PROPOSED] |

### 4.5 CampaignRecommendations

| Field | Type | Req | Description | Status |
| --- | --- | --- | --- | --- |
| rec_id | str | yes | `c-<week>-<blood_type>-<area_id>` | [APPROVED] |
| week | str | yes | ISO week `2027-W02` | [PROPOSED] |
| blood_type | BloodType | yes | | [APPROVED] |
| area_id | str | yes | | [APPROVED] (`area`) |
| suggested_date | date | yes | | [APPROVED] |
| suggested_time | str `HH:MM` | yes | | [APPROVED] |
| location | str | no | Venue name, staff-editable ([OPEN] OQ-12 source) | [APPROVED] |
| donors_registered | int | yes | | [APPROVED] |
| expected_donors | float | yes | Predicted by the campaign model M2 | [APPROVED] |
| rule_score | float | yes | R score 0..1, for comparison only | [PROPOSED] |
| method | RecommendationMethod | yes | Which method ranked it. New ones are always `m2_model`; `rule` exists only in rows saved before 27 December 2026 | [PROPOSED] |
| factors | dict | yes | Values and contributions of the rule score, for comparison | [PROPOSED] |
| reason | str | yes | Plain-language explanation | [APPROVED] |
| status | RecommendationStatus | yes | | [APPROVED] |
| actual_donations | int | no | Entered after the campaign | [APPROVED] |
| decided_by, decided_at | str / datetime | no | | [PROPOSED] |

### 4.6 DemandForecasts

| Field | Type | Req | Description | Status |
| --- | --- | --- | --- | --- |
| blood_type | BloodType | yes | Key part 1 | [APPROVED] |
| week | str | yes | Key part 2 | [APPROVED] |
| centre_id | str | yes | | [APPROVED] |
| predicted_units | float | yes | | [APPROVED] |
| actual_units | int | no | | [APPROVED] |
| model_version | str | yes | | [APPROVED] |

### 4.7 AgentDecisions [PROPOSED]

| Field | Type | Description |
| --- | --- | --- |
| request_id | str | Key part 1 |
| decided_at | datetime | Key part 2. If two decisions share a microsecond, the later one is stored one microsecond later |
| step | AgentStep | |
| action | str | `propose`, `send_wave`, `wait`, `escalate`, `widen_area`, `book`, `promote_standby`, `reopen`, `reconfirm`, `notify_staff`, `error` |
| facts | dict | Numbers behind the decision (confirmed, target, missing, wave size, expected) |
| reason | str | Deterministic reason text |
| explanation | str | LLM or template sentence for staff |

### 4.8 ProcessedUpdates [PROPOSED]

| Field | Type | Description |
| --- | --- | --- |
| update_id | int | Telegram update ID (key) |
| processed_at | datetime | |
| expires_at | int | Epoch seconds; DynamoDB TTL 7 days |

### 4.9 Campaigns (held campaign history) [PROPOSED]

| Field | Type | Description |
| --- | --- | --- |
| campaign_id | str | key |
| area_id | str | |
| date | date | |
| slot | str | `morning` / `afternoon` |
| target_blood_types | list[BloodType] | |
| features | dict | Pre-campaign feature snapshot (06 §3.4) |
| donations | int | Actual donations |
| source | str | `simulated` / `recommendation:<rec_id>` |

### 4.10 Reference data files

`config/areas.yaml` ([OPEN] values, OQ-08):

```yaml
areas:
  - id: bole
    name: Bole
    x_km: 0.0        # approximate position on a local grid (km); team to fill
    y_km: 0.0
    adjacent: [yeka, kirkos]
```

`config/centres.yaml` ([OPEN] values, OQ-11):

```yaml
centres:
  - id: bole_centre
    name: Bole centre            # placeholder
    area_id: bole
    slots: ["08:00", "10:00", "14:00"]   # placeholder donation time slots
```

Distance between areas: Euclidean distance between `(x_km, y_km)` points ([PROPOSED]; the guide's simulator used the same idea).

## 5. Access patterns

| # | Pattern | Table | Key / method | Local | DynamoDB |
| --- | --- | --- | --- | --- | --- |
| A1 | Get donor by chat ID | Donors | `donor_id = tg-<chat>` | PK lookup | GetItem |
| A2 | List opted-in donors (optionally by blood type) | Donors | filter | SQL on indexed columns | Scan with filter (demo size); GSI on `blood_type` later |
| A3 | Get / update request with version | Requests | PK + version condition | `UPDATE ... WHERE version = ?` | ConditionExpression |
| A4 | List requests (newest first, by status) | Requests | scan + sort | SQL | Scan (demo size) |
| A5 | Contacts for a request | Contacts | PK `request_id` | SQL | Query |
| A6 | Open contacts for a donor | Contacts | filter donor_id | Index on donor_id | Scan (demo) or GSI `donor_id` ([PROPOSED] when needed) |
| A7 | Unclear replies | Contacts | `needs_staff_review = true` | SQL | Scan (demo) |
| A8 | Bookings for a request | Bookings | filter request_id | SQL | Scan (demo) or GSI |
| A9 | Decisions for a request | AgentDecisions | PK `request_id` | SQL | Query |
| A10 | Seen update? | ProcessedUpdates | PK | SQL | GetItem / conditional Put |
| A11 | Recommendations by week | CampaignRecommendations | filter week | SQL | Scan |
| A12 | Training export | Contacts + Bookings + Donors | full read | SQL | Scan (weekly) |

## 6. Local SQLite mapping [PROPOSED]

Each table is created as:

```sql
CREATE TABLE IF NOT EXISTS donors (
  donor_id TEXT PRIMARY KEY,
  blood_type TEXT, opted_in INTEGER, area_id TEXT,   -- indexed copies of fields used in filters
  doc TEXT NOT NULL                                   -- the full item as JSON
);
CREATE INDEX IF NOT EXISTS idx_donors_bt ON donors(blood_type, opted_in);
```

The adapter keeps the indexed columns in sync with the JSON document on every write. Composite keys (`contacts`, `demand_forecasts`, `agent_decisions`) use composite primary keys. Version checks use `UPDATE ... WHERE request_id = ? AND version = ?` and treat zero affected rows as a conflict.

## 7. DynamoDB mapping [APPROVED tables; PROPOSED details]

- Provisioned capacity: Donors, Contacts and Bookings 2 read / 2 write units, the other six tables 1 / 1. That is 12 / 12 per stage, so dev and demo fit into the free 25 / 25 together.
- All reads are strongly consistent, because the agent reads its own writes within one wake-up.
- DemandForecasts uses the sort key `week_centre` (`2027-W02#bole_centre`).
- DynamoDB does not keep the order of keys inside a map. Code must read `features`, `facts` and `factors` by name.
- Numbers are stored as `Decimal`; the adapter converts floats with `Decimal(str(x))` and back.
- `ProcessedUpdates` uses TTL on `expires_at`.
- Conditional writes: `attribute_not_exists` for new contacts, bookings and processed updates; `version = :v` for requests.
- GSIs are not needed for the demo; add `donor_id` on Contacts and `blood_type` on Donors if scans become slow.

## 8. Consistency rules (schema ↔ API)

- API schemas in [05-api-spec.md](05-api-spec.md) expose these field names unchanged, except: `phone` and `telegram_chat_id` are never returned by the API; `full_name` is returned only to `bank_staff` ([PROPOSED]).
- Enum values in the API equal the values in §3.

## 9. Fields added while building

| Table | Field | Why |
| --- | --- | --- |
| Requests | `cooldown_override` | Bank staff may ignore the 7-day pause for one request (OQ-17) |
| Requests | `cancel_reason` | Shown to staff |
| CampaignRecommendations | `features` | The facts at the time of the advice. When the result is saved they become training data |
| CampaignRecommendations | `decided_by`, `decided_at` | Who accepted or rejected it |
