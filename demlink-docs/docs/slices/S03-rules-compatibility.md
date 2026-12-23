# S03. Eligibility rules, compatibility, areas and buffer

**Read first**: [06-ai-ml](../06-ai-ml.md) §4.1 and §4.2, [01-overview](../01-overview-and-requirements.md) FR-RCT-01 and FR-REQ-02, [04-database](../04-database.md) §4.10, [13-open-questions](../13-open-questions.md) OQ-05, OQ-06, OQ-08, OQ-09, OQ-17, DI-07, ADR-014.

## 1. Objective and expected outcome

Implement the deterministic rules that decide who may be contacted, the blood-type compatibility policy, area distances and search radius, and the confirmation target. When done, `find_potential_donors` returns exactly the donors who pass every rule, with reason codes for those who do not.

## 2. Scope

- `app/eligibility_rules.yaml` and `app/rules.py` (`is_potential_donor`, `find_potential_donors`, `confirm_target`, `buffer_factor_for`).
- `app/services/compatibility.py` (`accepted_donor_types`, policy `exact` only; `red_cell_compatible` raises `NotImplementedError` until OQ-06 is decided).
- `app/services/areas.py`: load `config/areas.yaml` and `config/centres.yaml`; `distance_km(area_a, area_b)`; `areas_within(centre_id, radius_km)`; `radius_for_level(level)`.
- Rule checks 1 to 12 in the order of 06 §4.2, with reason codes from 05 §5.3.

## 3. Explicit exclusions

Ranking, waves (S07); compatible-type policy (blocked by OQ-06); cooldown override (OQ-17).

## 4. Dependencies and prerequisites

S02. Decisions: OQ-05 (weight wording; implement as "band == 45_or_more" either way), OQ-08 (area values; placeholders allowed for tests), OQ-09 (radius steps; default `[5, 10, 20, 1000]`).

## 5. Components and modules

Rules, compatibility, areas.

## 6. Files and folders

```
backend/app/eligibility_rules.yaml  backend/app/rules.py
backend/app/services/{compatibility,areas}.py
backend/config/{areas,centres,recruitment}.yaml (values)
tests/unit/test_rules.py  tests/unit/test_compatibility.py  tests/unit/test_areas.py
tests/fixtures/{areas_test,centres_test}.yaml  tests/fixtures/donors_small.json
```

## 7. Implementation steps

1. `eligibility_rules.yaml`:
   ```yaml
   min_age_years: 18
   max_age_years: 65
   min_interval_days: 90
   contact_cooldown_days: 7
   buffer_factor: {normal: 1.5, urgent: 2.0}
   ```
2. Load and validate the YAML once (missing key → `ConfigError`).
3. `age_on(dob, today)` in whole years.
4. `is_potential_donor(donor, req, now, contacted_for_request, active_booking_donor_ids, allowed_area_ids)` returns `(bool, reason)` checking, in order: registered, opted_in, reachable, blood type in `req.accepted_donor_types`, age, weight band, interval by date, interval by self-report (DI-07: `under_3_months` blocks until `last_donation_band_at + 90 days`), cooldown (`last_contacted_at` within 7 days), already contacted, active booking elsewhere, area allowed.
5. `find_potential_donors(deps, req, now)` gathers inputs from repositories and areas (radius from `req.search_radius_level`) and filters.
6. `confirm_target(units, factor) = ceil(units × factor)`, using a small epsilon guard so `4 × 1.5 = 6` exactly.
7. `buffer_factor_for(urgency, centre_id, learned=None)`: learned value if provided and valid, else YAML.
8. Areas: Euclidean distance on `(x_km, y_km)`; `areas_within(centre_id, r)` uses the centre's area.
9. Fixtures: 10 donors, each designed to fail exactly one rule (plus 2 that pass).

## 8. Interfaces, contracts and data structures

```python
def is_potential_donor(donor: Donor, req: BloodRequest, now: datetime,
                       contacted_for_request: set[str],
                       active_booking_donor_ids: set[str],
                       allowed_area_ids: set[str]) -> tuple[bool, str]: ...
def find_potential_donors(deps: Deps, req: BloodRequest, now: datetime) -> list[Donor]: ...
def confirm_target(units_needed: int, buffer_factor: float) -> int: ...
def buffer_factor_for(urgency: str, centre_id: str, learned: float | None = None) -> float: ...
def accepted_donor_types(request_blood_type: str, policy: str = "exact") -> list[str]: ...
def distance_km(area_a: str, area_b: str) -> float: ...
def areas_within(centre_id: str, radius_km: float) -> set[str]: ...
def radius_for_level(level: int) -> float: ...
```

(05 §5.3 gives the shorter public form; the extra parameters here are computed inside `find_potential_donors`.)

## 9. Acceptance criteria

1. Each of the 12 rules has a passing and a failing test with the right reason code.
2. Boundaries: age exactly 18 and exactly 65 pass; 17 and 66 fail; interval exactly 90 days passes, 89 fails; cooldown exactly 7 days passes, 6 days fails.
3. `unknown` blood type never passes.
4. `confirm_target(4, 2.0) == 8`, `(4, 1.5) == 6`, `(1, 1.5) == 2`, `(3, 1.5) == 5`.
5. The first failing rule's reason is returned (order fixed).
6. Rules read numbers from YAML only (test changes YAML and sees new behaviour).

## 10. Test scenarios

Table-driven test with `donors_small.json`: donor → expected reason. Plus: STOP donor (opted_in false) → `not_opted_in`; donor with band `under_3_months` reported 100 days ago → passes interval; reported 10 days ago → `interval_self_reported`; donor with active booking for another request → `active_booking`; donor outside radius → `area`.

## 11. Commands

```bash
pytest tests/unit/test_rules.py tests/unit/test_compatibility.py tests/unit/test_areas.py -q
pytest -q
```

## 12. Expected test results

All pass; at least 25 rule test cases.

## 13. Error handling and edge cases

Missing `date_of_birth` on a registered donor → reason `not_registered` (data error, logged); unknown area ID → excluded with reason `area`, logged as a warning; leap-day birthdays handled by `age_on`.

## 14. Security and safety

These rules are safety-critical. No other code may bypass them. Values must be confirmed with the blood bank before a pilot (MED-02).

## 15. Documentation updates

Record the decided values of OQ-05, OQ-08, OQ-09 in 13 and in the YAML comments.

## 16. Definition of Done

- [ ] All 12 rules with reason codes, in order
- [ ] Boundary tests pass
- [ ] Areas and radius helpers tested
- [ ] Common Definition of Done met
