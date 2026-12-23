# S16. Evaluation harness and local end-to-end

**Read first**: [09-testing-strategy](../09-testing-strategy.md) (all), [06-ai-ml](../06-ai-ml.md) §6, [12-roadmap](../12-roadmap.md) §5 (demo script).

## 1. Objective and expected outcome

Prove the system works locally end to end and produce the evaluation evidence for the report: model vs baseline, mixed vs pure waves, classifier accuracy, campaign method comparison. When done, one command produces the comparison tables and charts, the e2e test passes, and the team can rehearse the demo locally.

## 2. Scope

- `learning/evaluate.py`: run N simulated requests under policies `baseline` (nearest-first, fixed buffer, share 0), `model` (model ranking, learned buffer, share 0) and `model_mixed` (model + configured exploration) with the same seeds; metrics per 09 §5; output CSV, JSON and PNG charts (matplotlib) in `var/reports/`.
- `tests/e2e/test_full_flow.py`: registration via fake driver → request creation via API → approval → waves → answers → Booked → reconfirmation with one cancellation → promotion → outcomes → Completed → learning job → recommendations.
- `docs/demo-local.md`: step-by-step local demo (fake donors or dev bot + dashboard).
- Final review that every FR has a test or manual check (traceability table in `docs/14-readiness-audit.md` appendix or a new `docs/traceability.md`).

## 3. Explicit exclusions

New features; AWS.

## 4. Dependencies and prerequisites

S09, S11, S14, S15.

## 5. Components and modules

All local components; evaluation script.

## 6. Files and folders

```
learning/evaluate.py  tests/e2e/test_full_flow.py
docs/demo-local.md  docs/traceability.md
var/reports/ (generated, git-ignored)
```

## 7. Implementation steps

1. Evaluation runner: fresh SQLite per policy, same donors and request seeds; accelerated fake clock; simulated donor answers via S04 behaviour; collect metrics: donors per 10 messages, time to fill, fill rate, messages per donation, escalations, explore vs exploit donation rate.
2. Classifier accuracy via S09 script (fake provider locally; Bedrock in S19).
3. Campaign comparison via S12 training output.
4. Charts: bar charts for each metric by policy; save PNGs.
5. E2E test with all fakes; asserts on final states and message counts.
6. Demo document and traceability table.

## 8. Interfaces, contracts and data structures

`python -m learning.evaluate --requests 100 --seed 7 --policies baseline,model,model_mixed --out var/reports/eval-<date>`.

Output JSON: `{policy: {donors_per_10_messages, mean_minutes_to_fill, fill_rate, messages_per_donation, escalation_rate, explore_donation_rate}}`.

## 9. Acceptance criteria

1. Evaluation runs reproducibly (same seed → same numbers).
2. Report table and charts generated.
3. E2E test passes in the default suite in under 60 seconds.
4. Every FR in 01 maps to at least one test or manual checklist item.
5. Local demo rehearsed once by the team (noted in the report).

## 10. Test scenarios

E2E as described; evaluation determinism test (small N).

## 11. Commands

```bash
python -m learning.evaluate --requests 100 --seed 7 --policies baseline,model,model_mixed
pytest tests/e2e -q
pytest -q
```

## 12. Expected test results

All pass; evaluation prints the comparison table. Whether the model beats the baseline is a result, not a test assertion; report honestly.

## 13. Error handling and edge cases

A policy run that fails is reported with the error and does not stop the others.

## 14. Security and safety

Charts and reports labelled "simulated data".

## 15. Documentation updates

`docs/demo-local.md`, `docs/traceability.md`, results summary in the report.

## 16. Definition of Done

- [ ] Evaluation outputs generated and reproducible
- [ ] E2E test passes
- [ ] Traceability complete
- [ ] Common Definition of Done met
