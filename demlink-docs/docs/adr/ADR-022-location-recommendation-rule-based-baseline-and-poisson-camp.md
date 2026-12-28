# ADR-022: Location recommendation: rule-based baseline and Poisson campaign model

**Status**: Accepted (approved by Sara, 25 December 2026). Amended by Sara on 27 December 2026: M2 is always the source of recommendations

## Context

The team asked for rule-based scoring with normalisation and weights, a synthetic campaign dataset and a trained model compared with the baseline; the guide's approved method sums show-up scores (M1).

## Decision

Keep M1; add rule-based score R (five min-max normalised factors with configurable weights) and campaign model M2 (scikit-learn PoissonRegressor exported to JSON); the newest trained M2 always makes the recommendations.

- R and M1 are computed for comparison only. They never replace M2.
- The comparison (M2 against R on top-1 hit rate and against M1 on MAE) is stored with every model as a quality note. It does not decide whether the model is used.
- Without a trained model there are no recommendations. The system says "No campaign model is trained yet".
- Bank staff accept or reject every recommendation. The decision is stored with user and time. Nothing is scheduled automatically.

Until 27 December 2026, M2 ranked only if it passed the comparison. Otherwise R ranked, which staff could easily overlook.

## Consequences

Transparent baseline plus a learning model without new dependencies; weights are a team choice to approve. A newest model that is weaker than R or M1 is used too, so staff review and the numbers on the Models page matter. A new installation needs past campaigns (at least 50) and one training run before it can recommend anything.

All evaluation so far uses simulated data. On six simulated data sets M2 found the best area in 61% of the test weeks and R in 52%, and M2 passed the comparison in three of the six. The advantage is small, each test has only about 11 weeks, and it says nothing about real donors. Details: [AI_ML_GUIDE](../../developer/AI_ML_GUIDE.md) section 4.

## Alternatives considered

Gradient boosting regressor (less explainable), only M1; R as an automatic fallback (used until 27 December 2026).
