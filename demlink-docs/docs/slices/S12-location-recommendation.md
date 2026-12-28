# S12. Donation location recommendation

**Read first**: [06-ai-ml](../06-ai-ml.md) §3, [03-data-flows](../03-data-flows.md) §9, [04-database](../04-database.md) §4.5 and §4.9, [05-api-spec](../05-api-spec.md) §3 (campaigns), ADR-022, [13-open-questions](../13-open-questions.md) OQ-12, DI-10, DI-13.

## 1. Objective and expected outcome

Implement campaign location recommendations with three methods: rule-based score R, the approved show-up-sum M1 and the trained campaign-turnout model M2. Generate a synthetic campaign dataset, train and evaluate M2 against R and M1, integrate M2 with explanations and R for comparison, and expose the campaign endpoints. When done, `python -m app.cli recommend --week <w>` produces three explained recommendations per target blood type, and an evaluation report compares the methods.

## 2. Scope

- `config/campaign_rules.yaml` (factors, weights, caps, defaults).
- `simulator/campaigns.py` + CLI `seed-campaigns` (06 §3.4).
- `services/campaigns.py`: candidate generation, R scoring with normalisation, M1, M2 prediction, ranking by M2, top-N, explanation, persistence.
- `ml/campaign_model.py`: feature builder for campaigns and pure-Python Poisson prediction.
- `learning/train_campaign.py` + `notebooks/campaign_model.ipynb`: train `PoissonRegressor`, evaluate (MAE, deviance, top-1 hit rate, Spearman) for R, M1, M2; export JSON; comparison note.
- CLI `train-campaign`, `recommend`.
- API: `GET /campaigns`, `POST /campaigns/generate`, `POST /campaigns/{rec_id}/decision`, `POST /campaigns/{rec_id}/result`.
- Forecast input: use `services/forecasting.py` if S15 is done; otherwise a simple stub ranking blood types by requested units in the last 4 weeks (same definition, DI-13).

## 3. Explicit exclusions

Dashboard screen (S14); weekly automation (S15).

## 4. Dependencies and prerequisites

S04 (donors and hidden traits), S10 (show-up model for M1 and the m1 feature). Approval of ADR-022 (factors, weights, M2). OQ-12 (days and slots; defaults allowed).

## 5. Components and modules

Campaign simulator, campaign service, campaign model, training script, repositories (CampaignRecommendations, Campaigns), Staff API.

## 6. Files and folders

```
backend/config/campaign_rules.yaml
simulator/campaigns.py
backend/app/services/campaigns.py  backend/app/ml/campaign_model.py
learning/train_campaign.py  notebooks/campaign_model.ipynb
backend/app/api/main.py (update)  backend/app/cli.py (update)
tests/unit/test_campaign_rules.py  tests/unit/test_campaign_model.py  tests/unit/test_campaign_sim.py
tests/integration/test_api_campaigns.py
```

## 7. Implementation steps

1. `campaign_rules.yaml`:
   ```yaml
   weights: {donor_supply: 0.35, past_turnout_rate: 0.25, engagement: 0.15, campaign_recency: 0.15, availability: 0.10}
   recency_cap_days: 90
   availability_window_days: 14
   min_donors_for_campaign: 5
   top_n: 3
   target_types_count: 2
   default_day: saturday        # [OPEN] OQ-12
   default_time: "09:00"        # [OPEN] OQ-12
   slots: {morning: "09:00", afternoon: "14:00"}
   ```
   Validate that weights sum to 1 (±0.001).
2. Campaign simulator per 06 §3.4: 400 campaigns over 52 weeks, seed fixed, save to Campaigns table and `var/campaigns.csv` with the pre-campaign features and `donations`.
3. Candidate generation per 06 §3.2.
4. R: raw factors, min-max normalisation per type across areas (0.5 when equal), weighted sum, factor breakdown saved in `factors`.
5. M1: sum of `show_up_score` for eligible donors of the type in the area (campaign context: `is_urgent=0`, `is_morning` from the slot, distance 0 because the campaign is in the area, [PROPOSED]).
6. M2: features per 06 §3.4; `exp(intercept + Σ coef × scaled)`; for each area evaluate each candidate day and slot of the week and keep the best.
7. Ranking: always by the newest trained M2, `expected_donors` = M2. R is stored for comparison. No trained model → `InvalidState` "No campaign model is trained yet", nothing is changed (ADR-022, amended on 27 December 2026).
8. Explanation template (06 §3.6) from the two largest M2 contributions.
9. Persist with `rec_id = c-<week>-<type>-<area>`; regenerate overwrites `proposed` ones for that week, never `accepted` or `done`.
10. Training: time split 80/20; metrics for R, M1, M2; comparison note `promoted` (06 §3.4); save in model store `campaign` and always put in use.
11. Endpoints per 05 §3; result recording creates a Campaigns row (`source=recommendation:<rec_id>`).

## 8. Interfaces, contracts and data structures

05 §3 campaigns; 04 §4.5 and §4.9; 06 §3. Function contracts:

```python
def rule_scores(candidates: list[AreaCandidate], cfg: CampaignRulesConfig) -> list[ScoredCandidate]: ...
def m1_expected(area_id: str, blood_type: str, deps: Deps, now: datetime) -> float: ...
def m2_predict(features: dict[str, float], model: dict) -> float: ...
def recommend(week: str, deps: Deps, top_n: int = 3) -> list[CampaignRecommendation]: ...
```

## 9. Acceptance criteria

1. Normalisation and weighting reproduce a hand-calculated 3-area example exactly.
2. Equal factor values across areas give 0.5 for that factor.
3. Weights not summing to 1 → configuration error at startup.
4. Areas below `min_donors_for_campaign` are never recommended.
5. The newest M2 model ranks, also when it did not pass the comparison (`method` = `m2_model`). Without a model there are no recommendations and staff see "No campaign model is trained yet". R never replaces M2.
6. M2 pure-Python prediction equals scikit-learn `predict` to 4 decimals on 20 rows.
7. The evaluation prints MAE (M1, M2), top-1 hit rate and Spearman (R, M1, M2) for the test weeks.
8. Accepted or done recommendations are not overwritten by regeneration.
9. Result recording requires `accepted` status; creates a history row.

## 10. Test scenarios

| Test | Expected |
| --- | --- |
| hand example R | exact scores and order |
| equal factors | 0.5 |
| weights invalid | ConfigError |
| min donors | area excluded |
| no model | 409, no ranking by R, earlier proposals stay |
| weaker model | still used |
| m2 parity | 4 decimals |
| simulator determinism | same seed same CSV |
| regenerate keeps accepted | unchanged |
| API decision / result | status transitions; 409 on wrong state |
| explanation | contains area, type and two factor phrases |

Worked example for the hand test (one blood type, three areas):

| Area | donor_supply | past_turnout_rate | engagement | recency (days) | availability |
| --- | --- | --- | --- | --- | --- |
| A | 40 | 0.30 | 0.60 | 90 | 0.80 |
| B | 20 | 0.40 | 0.50 | 30 | 0.90 |
| C | 10 | 0.20 | 0.70 | 60 | 0.70 |

Normalised: A = (1.0, 0.5, 0.5, 1.0, 0.5), B = (0.333, 1.0, 0.0, 0.0, 1.0), C = (0.0, 0.0, 1.0, 0.5, 0.0). With the default weights: R(A) = 0.35 + 0.125 + 0.075 + 0.15 + 0.05 = 0.750; R(B) = 0.1167 + 0.25 + 0 + 0 + 0.10 = 0.467; R(C) = 0 + 0 + 0.15 + 0.075 + 0 = 0.225. Order A, B, C.

## 11. Commands

```bash
python -m app.cli seed-campaigns --campaigns 400 --seed 42
python -m app.cli train-campaign
python -m app.cli recommend --week 2027-W02
pytest tests/unit/test_campaign_rules.py tests/unit/test_campaign_model.py tests/unit/test_campaign_sim.py tests/integration/test_api_campaigns.py -q
```

## 12. Expected test results

All pass; the training command prints the comparison table.

## 13. Error handling and edge cases

No target types (no shortage) → no recommendations, message logged. Fewer than 3 eligible areas → fewer recommendations. M2 prediction overflow (very large exponent) → cap at `eligible_donors_type`.

## 14. Security and safety

Recommendations show counts only, no donor identities. Data labelled simulated. Staff decide; the system never schedules a campaign itself.

## 15. Documentation updates

If weights or factors change after approval, update 06 §3.3 and ADR-022 (new ADR if the decision changes).

## 16. Definition of Done

- [ ] R, M1, M2 implemented; comparison printed
- [ ] Hand example test passes
- [ ] Endpoints implemented
- [ ] Common Definition of Done met
