# S07. Ranking, mixed waves and sending

**Read first**: [06-ai-ml](../06-ai-ml.md) §2.3, §2.6 to §2.8, §4.3, §4.4, [03-data-flows](../03-data-flows.md) §4, [07-agent](../07-agent.md) §5 (find, rank, send_wave), [13-open-questions](../13-open-questions.md) OQ-07, DI-03, DI-14, ADR-009, ADR-020.

## 1. Objective and expected outcome

Implement feature computation, the show-up predictor (baseline and JSON model, pure Python), donor ranking with reasons, effective-missing calculation, mixed wave selection, and the `send_wave` tool that creates contacts and sends invitation messages. When done, given a request, the system can compute and send one wave locally (to the console messenger).

## 2. Scope

- `ml/features.py` (full): `showup_features(donor, req, now, history, areas)`; `DonorHistory` built from Contacts and Bookings before `now`.
- `ml/predict.py`: `show_up_score(features, model)`, `top_reasons(features, model, k)`, model JSON validation, baseline.
- `services/ranking.py`: `rank_donors`.
- `services/waves.py`: `effective_missing`, `choose_wave` (exploit + explore), `WaveConfig` from `recruitment.yaml`.
- `agent/tools.py` (first part): `find_potential_donors`, `rank_donors`, `send_wave` (no scheduling yet).
- Invitation message template `request_invite` with `ans:yes:<id>` / `ans:no:<id>` buttons.

## 3. Explicit exclusions

Agent loop, timers, roles (S08, S11); model training (S10).

## 4. Dependencies and prerequisites

S03, S04, S06. Decision on OQ-07 / ADR-020 (if not approved, implement with `exploration_share = 0` default and keep the code path tested). DI-03 decision (default `subtract_pending: true`, configurable). DI-14 stays open: implement the guide's sum rule as specified.

## 5. Components and modules

Features, predictor, ranking, waves, send_wave tool, messenger, repositories.

## 6. Files and folders

```
backend/app/ml/{features,predict}.py
backend/app/services/{ranking,waves}.py
backend/app/agent/tools.py
backend/config/recruitment.yaml
tests/unit/test_features.py  test_predict.py  test_ranking.py  test_waves.py
tests/integration/test_send_wave.py
tests/fixtures/showup_model_test.json
```

## 7. Implementation steps

1. `DonorHistory`: from contacts with `sent_at < now`: counts of contacts, answered, yes, primary bookings, no-shows; `past_donations` from the donor.
2. Features exactly as 06 §2.3, including defaults and caps; return a dict with the 8 keys in the model's order.
3. Predictor: validate model JSON (`kind == "showup"`, same feature list, equal array lengths, finite numbers); compute logistic score; baseline `1/(1+distance_km)` with version `baseline`.
4. `top_reasons`: contributions; map to phrases with templates (for example `distance_km` negative contribution small → "lives {d} km away").
5. `rank_donors`: load model once via `ModelStore.load("showup")`; score all; sort by score desc then `donor_id`.
6. `effective_missing(target, confirmed, pending, subtract_pending)`: pending = contacts with `intent=none`, `delivery_status=sent`, sent within the response window; expected = sum of their `show_up_score`.
7. `choose_wave(ranked, missing, cfg, urgent, rng)`:
   - `share = cfg.exploration_share_urgent if urgent else cfg.exploration_share`.
   - Explore pool: ranked donors with `past_contacts <= explore_max_past_contacts`, excluding the exploit picks.
   - Exploit: add in rank order until `sum(score) >= missing × (1 − share)` and count ≥ `ceil(min_wave × (1 − share))`.
   - `explore_n = max(1, round(len(exploit) × share / (1 − share)))` if `share > 0` and total ≥ 5; sample with `rng` from the explore pool.
   - Merge, clip to `[min_wave_size, max_wave_size]` (fill from remaining ranked donors if under 5 and available).
   - Return `WavePick` list with kinds.
8. `send_wave(req, picks, deps)`: for each pick, re-check `is_potential_donor` at send time (consent may have changed); `contacts.create(...)` (skip if exists); send invite; set `delivery_status` from `SendResult`; if `blocked`, set donor `reachable=False`; update donor `last_contacted_at`; finally increment `req.current_wave` with version check. Return `WaveResult(sent, failed, skipped, expected)`.

## 8. Interfaces, contracts and data structures

05 §5.3 and §5.4. `WaveConfig` fields equal `recruitment.yaml` keys (06 §4.4). `WaveResult`:

```python
class WaveResult(BaseModel):
    wave_number: int
    sent: int
    failed: int
    skipped: int
    exploit: int
    explore: int
    expected: float
```

## 9. Acceptance criteria

1. Pure-Python score equals the reference values stored in `showup_model_test.json` fixture tests to 4 decimals (reference values precomputed with scikit-learn in S10; until then, hand-computed).
2. Baseline used and labelled when no model or an invalid model exists.
3. Ranking is deterministic.
4. With share 0, `choose_wave` equals the guide's rule (stop when score sum ≥ missing; min 5; max 40).
5. With share 0.2 and enough candidates, about 20% of the wave is `explore` (exact count per formula), all explore donors meet the low-history condition.
6. `send_wave` never contacts a donor twice for the same request, even if called twice.
7. A donor who sent STOP after ranking is skipped at send time.
8. Contact stores score, model version, features and kind.

## 10. Test scenarios

| Test | Expected |
| --- | --- |
| features first contact | prior yes rate, days 365 |
| features no leakage | contacts after `now` ignored |
| predict baseline | distance 1 → 0.5 |
| predict invalid model (missing feature) | baseline |
| guide example | scores 0.82, 0.74, 0.69, 0.61, 0.55, 0.48, 0.40, 0.33 with missing 4 → 7 donors |
| min size | missing 1 with high scores → 5 donors |
| max size | missing 30 with low scores → 40 donors |
| explore share | share 0.2 → explore count per formula |
| explore pool empty | all exploit, no error |
| effective missing | 2 pending with 0.5 each, target 8, confirmed 3 → 4.0 |
| subtract off | → 5 |
| send twice | second call sends 0 |
| blocked donor | delivery failed, reachable false |

## 11. Commands

```bash
pytest tests/unit/test_features.py tests/unit/test_predict.py tests/unit/test_ranking.py tests/unit/test_waves.py tests/integration/test_send_wave.py -q
```

## 12. Expected test results

All pass.

## 13. Error handling and edge cases

No candidates → empty wave, caller decides (S11). NaN feature (missing area) → donor skipped with warning. Model file unreadable → baseline. Telegram failure on some messages → others continue.

## 14. Security and safety

Rules re-checked at send time (CON-02). Explore donors always come from the eligible list. Feature snapshots contain no names or phones.

## 15. Documentation updates

If formula details change (rounding of `explore_n`), update 03 §4 and 06 §4.4.

## 16. Definition of Done

- [ ] Features, predictor, ranking, waves, send_wave implemented and tested
- [ ] Guide's worked example reproduced in a test
- [ ] Common Definition of Done met
