# S15. Weekly learning job and forecasting

**Read first**: [06-ai-ml](../06-ai-ml.md) §2.4 to §2.10 and §3.4 to §3.5, [03-data-flows](../03-data-flows.md) §8, [05-api-spec](../05-api-spec.md) §3 (model endpoints).

## 1. Objective and expected outcome

Implement the weekly learning job that exports finished data, retrains the show-up model (with its promotion rule) and the campaign model (always used), recomputes the learned buffer, updates demand forecasts and refreshes recommendations; plus the model metrics and retrain endpoints. When done, `python -m app.cli learn` runs the whole job locally and request creation uses the learned buffer when enough data exists.

## 2. Scope

- `learning/job.py`: `run_learning(deps) -> LearningReport` (export → train showup → train campaign → learned buffer → forecasts → recommendations → metrics).
- `services/forecasting.py`: weekly demand per blood type and centre (DI-13 definition), formula 06 §2.10, `DemandForecasts` rows with `model_version="ma4-v1"`.
- Learned buffer computation and storage (in the model store as `kind: buffer` JSON, [PROPOSED]) and its use in `buffer_factor_for` (S03 function gets the learned value).
- API: `GET /model/metrics`, `POST /model/retrain` (demo mode only).
- CLI `learn`.
- Handler `learning.job.handler(event, context)` for AWS (used in S20).

## 3. Explicit exclusions

Container image and schedule on AWS (S20).

## 4. Dependencies and prerequisites

S10, S12.

## 5. Components and modules

Learning job, forecasting, training scripts, model store, recruitment (buffer use), campaigns, Staff API.

## 6. Files and folders

```
learning/job.py  backend/app/services/forecasting.py
backend/app/rules.py (buffer_factor_for uses learned values)
backend/app/api/main.py (update)  backend/app/cli.py (learn)
tests/unit/test_forecasting.py  tests/unit/test_learned_buffer.py  tests/integration/test_learning_job.py
```

## 7. Implementation steps

1. Export: finished contacts (request Completed or Cancelled after outcomes) joined with bookings → DataFrame with stored features and label.
2. Train show-up (S10 function) with promotion; record metrics.
3. Train campaign model (S12 function) and always put it in use, if ≥ 50 campaigns exist; else skip with reason.
4. Learned buffer per centre × urgency: confirmed primaries and donated counts over finished requests; apply 06 §2.9 rule (min 20 confirmations, clamp 1.2 to 2.5); save JSON `{centre: {urgency: value}}` with counts.
5. Forecast: weekly units for the last 52 weeks; next week's forecast per type and centre; save rows; also fill `actual_units` for past weeks.
6. Recommendations for next week via `campaigns.recommend`; without a campaign model skip with the reason "No campaign model is trained yet".
7. `LearningReport`: what was trained, promoted or skipped (with reasons), metrics, buffer values, forecast count, recommendation count; saved to `var/reports/learning-<timestamp>.json` locally (S3 on AWS via ModelStore `kind: report`).
8. Endpoints: metrics compose the model store history; retrain runs the job (synchronously locally) only when `DEMO_MODE=true`.

## 8. Interfaces, contracts and data structures

05 §3 model endpoints; 06 §2.9, §2.10.

```python
class LearningReport(BaseModel):
    started_at: datetime; finished_at: datetime
    showup: dict; campaign: dict; buffer: dict
    forecasts_written: int; recommendations_written: int
    skipped: list[str]
```

## 9. Acceptance criteria

1. `learn` completes on seeded data and writes a report.
2. A show-up model is put in use only under its promotion rule. The campaign model is always put in use; the report says whether it passed the comparison (ADR-022).
3. Learned buffer used for new requests only with ≥ 20 confirmations; otherwise YAML values; values clamped.
4. Forecast formula reproduces a hand example (4-week mean; seasonal blend when 52 weeks exist).
5. `/model/metrics` returns the 05 shape; `/model/retrain` returns 403 when not in demo mode.

## 10. Test scenarios

| Test | Expected |
| --- | --- |
| buffer insufficient data | YAML value |
| buffer clamp | show-up 0.9 → 1.2; 0.3 → 2.5 |
| buffer normal | 0.55 → 1.82 |
| forecast 4-week | [10, 12, 8, 10] → 10 |
| forecast seasonal | mean 10, last year 20 → 13 |
| job skips campaign | < 50 campaigns → skipped reason |
| retrain gating | DEMO_MODE false → 403 |

## 11. Commands

```bash
python -m app.cli learn
pytest tests/unit/test_forecasting.py tests/unit/test_learned_buffer.py tests/integration/test_learning_job.py -q
```

## 12. Expected test results

All pass; report JSON written.

## 13. Error handling and edge cases

Any step failing does not stop later independent steps; the report lists failures; previous models stay current.

## 14. Security and safety

Report contains aggregates only. Retrain endpoint limited to demo mode and bank_staff.

## 15. Documentation updates

Record where reports are stored (10, 11).

## 16. Definition of Done

- [ ] Job runs end to end locally
- [ ] Learned buffer and forecasts implemented and used
- [ ] Model endpoints implemented
- [ ] Common Definition of Done met
