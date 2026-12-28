# S04. Donor simulator and seed data

**Read first**: [06-ai-ml](../06-ai-ml.md) §2.3 and §5, [04-database](../04-database.md), [10-local-development](../10-local-development.md) §5, ADR-013.

## 1. Objective and expected outcome

Generate realistic simulated donors and a history of finished past requests (contacts, answers, bookings, outcomes) with hidden traits, store them through the repositories, and export a training CSV. When done, `python -m app.cli seed` fills the local database and `var/history.csv` is ready for model training.

## 2. Scope

- `simulator/simulate.py`: donor generation, request history generation, outcome simulation, CSV export.
- Hidden traits stored only in a separate file `var/sim_hidden_traits.json` (never in Donor documents, never as features).
- CLI `seed` and `add-test-donor`.
- Features stored on each simulated Contact exactly as defined in 06 §2.3 (computed with the same `ml/features.py` function, which this slice creates in a minimal form if S07 has not yet; S07 owns it afterwards).

## 3. Explicit exclusions

Campaign history (S12); live answering during a running request (that is `simulate-request` in S11, which reuses this module's behaviour functions).

## 4. Dependencies and prerequisites

S02 (store); S03 (rules, used to choose who was contacted in past requests). OQ-08 area values (placeholders allowed). OQ-22 blood type shares (guide values used until decided).

## 5. Components and modules

Simulator, repositories, `ml/features.py` (shared), CLI.

## 6. Files and folders

```
simulator/__init__.py  simulator/simulate.py  simulator/config.yaml
backend/app/ml/features.py (minimal or full)
backend/app/cli.py (seed, add-test-donor)
tests/unit/test_simulator.py
```

## 7. Implementation steps

1. `simulator/config.yaml`: donor count default 500, blood type shares (06 §5), area weights, age range 18 to 60, past donation choices `[0,0,1,2,3,5]`, reliability `Beta(4,3)`, morning preference 0.5, distance scale 15 km, effects (habit 1.15 / 0.8, urgent 1.2, slot mismatch 0.7), cap 0.95, yes multiplier 1.3 cap 0.97, deferral 0.20.
2. `make_donor(i, rng)`: registered, opted in, `donor_id = f"sim-{i:04d}"`, synthetic name "Simulated Donor 0001", phone `+2519000xxxxx` (fake range), plus hidden traits kept in a separate dict.
3. `show_up_probability(donor, hidden, request)` and `simulate_contact(...) -> (said_yes, came, deferred)` exactly as in 06 §5.
4. `simulate_history(n_requests, start_date, rng)`: for each past request (random type weighted by shares, units 1 to 6, urgency 30% urgent, centre from config), contact eligible donors in rank order (baseline nearest-first, waves of 10, until enough yes or donors run out); simulate answers; create Contacts (with features, score from baseline, `wave_slot_kind=exploit`), Bookings (primary up to target, rest standby), outcomes; set request `Completed`; advance time; update donors' `last_contacted_at`, `last_donation_date`, `past_donations`.
5. Use `random.Random(seed)` everywhere; same seed → same data.
6. Export `var/history.csv`: one row per contact with `request_id, donor_id, sent_at, <8 features>, donated` (label per 06 §2.2).
7. CLI `seed --donors N --requests M --seed S` (refuses if the database already has donors unless `--append` or after `reset-db`).
8. CLI `add-test-donor --chat-id ID --blood-type T --area A` creates a registered, opted-in donor `tg-<ID>`.

## 8. Interfaces, contracts and data structures

```python
def make_donor(i: int, rng: random.Random, cfg: SimConfig) -> tuple[Donor, HiddenTraits]: ...
def show_up_probability(donor: Donor, hidden: HiddenTraits, req: BloodRequest, areas) -> float: ...
def simulate_contact(donor, hidden, req, rng, cfg) -> tuple[bool, bool, bool]: ...
def simulate_history(deps: Deps, n_donors: int, n_requests: int, seed: int) -> SimSummary: ...
def export_history_csv(deps: Deps, path: str) -> int: ...      # rows written
```

CSV columns: `request_id,donor_id,sent_at,distance_km,past_donations,past_yes_rate,past_no_show_rate,days_since_last_contact,is_urgent,is_morning,age,donated`.

## 9. Acceptance criteria

1. `seed --donors 500 --requests 200 --seed 42` completes in under 60 seconds and creates 500 donors and 200 Completed requests.
2. Running twice from a reset database with the same seed produces identical CSV files (hash compare).
3. Blood type shares in the generated donors are within ±3 percentage points of the config for 1,000 donors.
4. Overall deferral among those who came is 20% ± 3%.
5. No hidden trait appears in any Donor document or CSV column.
6. Features in the CSV are computed from information before `sent_at` (tested on a hand-made history).

## 10. Test scenarios

| Test | Expected |
| --- | --- |
| determinism | same seed → same donors and CSV |
| shares | within tolerance |
| probability bounds | all p in [0, 0.95] |
| distance effect | nearer donors have higher mean p (statistical check with fixed seed) |
| no leakage | `past_yes_rate` for a donor's first contact equals the prior |
| hidden traits separated | Donor JSON has no `_reliability` |
| CSV schema | header equals the contract |

## 11. Commands

```bash
# Deletes the whole database. Never run it on one with real Telegram registrations.
python -m app.cli reset-db --yes && python -m app.cli init-db
python -m app.cli seed --donors 500 --requests 200 --seed 42
head -3 var/history.csv
pytest tests/unit/test_simulator.py -q
```

## 12. Expected test results

All pass; summary printed by `seed` shows counts of donors, requests, contacts, bookings and the donation rate.

## 13. Error handling and edge cases

Too few eligible donors for a past request → request completed with fewer donations (recorded, not an error). Database not empty → clear message.

## 14. Security and safety

Only synthetic names and fake phone numbers. Output labelled `data_source: simulated` in summaries.

## 15. Documentation updates

If simulator constants change, update 06 §5.

## 16. Definition of Done

- [ ] Donors and history generated deterministically
- [ ] CSV export matches the contract
- [ ] Hidden traits kept separate
- [ ] Common Definition of Done met
