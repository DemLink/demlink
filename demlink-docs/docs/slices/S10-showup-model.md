# S10. Show-up model training and evaluation

**Read first**: [06-ai-ml](../06-ai-ml.md) §2, [09-testing-strategy](../09-testing-strategy.md) §5 and §6, ADR-009, ADR-013.

## 1. Objective and expected outcome

Train the logistic-regression show-up model on simulated history, evaluate it against the nearest-first baseline, export it to JSON with metrics, and store it with versions in the file model store. When done, `python -m app.cli train-showup` produces a model the ranking service uses, and the notebook shows the same steps for learning and the report.

## 2. Scope

- `notebooks/showup_model.ipynb` (Colab-compatible; loads `history.csv`).
- `learning/train_showup.py`: `train(df) -> (model_json, metrics)`; same code as the notebook.
- `adapters/local/file_model_store.py`: versions in `var/models/<kind>/<version>.json`, pointer `var/models/<kind>/current.json`, `history()` from saved metrics.
- CLI `train-showup` (trains from `var/history.csv`, or exports first if missing), `model-rollback --kind showup`.
- Test: pure-Python predictor equals scikit-learn `predict_proba` on 20 rows (4 decimals).
- Regenerate `tests/fixtures/showup_model_test.json` with reference outputs.

## 3. Explicit exclusions

Weekly automation (S15); campaign model (S12); container image (S20).

## 4. Dependencies and prerequisites

S04 (history), S07 (features and predictor). OQ-16 (label; default per 06 §2.2).

## 5. Components and modules

Training script, notebook, file model store, predictor (test), CLI.

## 6. Files and folders

```
notebooks/showup_model.ipynb
learning/__init__.py  learning/train_showup.py  learning/requirements.txt (pandas, scikit-learn, matplotlib)
backend/app/adapters/local/file_model_store.py
backend/app/cli.py (train-showup, model-rollback)
tests/unit/test_train_showup.py  tests/unit/test_file_model_store.py
```

## 7. Implementation steps

1. Load CSV; check columns equal the contract (S04 §8).
2. Sort by `sent_at`; split 80/20.
3. Fit `make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))` on the 8 features.
4. Metrics: test AUC, baseline AUC (`-distance_km`), top-10 donors per request for model and baseline, train/test sizes, positive rate.
5. Export JSON as in 06 §2.6 (`mean_`, `scale_`, `coef_[0]`, `intercept_[0]`), `data_source` from the CSV source.
6. Promotion: save as a new version; set `current` only if no current model exists or test AUC ≥ current's AUC (store the comparison in metrics).
7. Notebook: same steps with plots (score distribution, top-10 comparison bar chart).
8. Learning-time dependencies live in `learning/requirements.txt`, not in the backend runtime requirements.

## 8. Interfaces, contracts and data structures

```python
def train(df: pd.DataFrame, current_model: dict | None) -> tuple[dict, dict, bool]: ...
    # returns (model_json, metrics, promoted)
```

ModelStore 05 §5.2. Model JSON 06 §2.6.

## 9. Acceptance criteria

1. With seed 42 data, model AUC > baseline AUC, and top-10 model > top-10 baseline (expected with the simulator's effects; if not, report and investigate rather than tune the test).
2. Pure-Python scores match scikit-learn to 4 decimals on 20 rows.
3. A worse model (for example trained on shuffled labels in a test) is not promoted.
4. Rollback sets `current` to the previous version.
5. Ranking (S07) picks up the new model without code changes.

## 10. Test scenarios

| Test | Expected |
| --- | --- |
| export schema | keys and lengths valid; predictor accepts it |
| parity | 20 rows equal to 4 decimals |
| time split | max train sent_at ≤ min test sent_at |
| promotion | better → promoted; worse → kept old |
| rollback | current changes |
| missing CSV columns | clear error |

## 11. Commands

```bash
pip install -r learning/requirements.txt
python -m app.cli train-showup
cat var/models/showup/current.json | head -20
pytest tests/unit/test_train_showup.py tests/unit/test_file_model_store.py -q
```

## 12. Expected test results

All pass; CLI prints AUC and top-10 numbers for model and baseline.

## 13. Error handling and edge cases

Only one class in the labels → refuse to train, keep current, report. Very small data (< 200 rows) → train but mark `low_data: true` in metrics and do not promote over an existing model.

## 14. Security and safety

Training data contains no names or phones (features only). Metrics carry `data_source: simulated`.

## 15. Documentation updates

Record the actual metrics in the report and, if the team wishes, in 06 §2.5 as "current results".

## 16. Definition of Done

- [ ] Notebook and script produce the same model
- [ ] Parity test passes
- [ ] Promotion and rollback work
- [ ] Common Definition of Done met
