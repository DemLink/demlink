# ADR-022: Location recommendation: rule-based baseline and Poisson campaign model

**Status**: Proposed

## Context

The team asked for rule-based scoring with normalisation and weights, a synthetic campaign dataset and a trained model compared with the baseline; the guide's approved method sums show-up scores (M1).

## Decision

Keep M1; add rule-based score R (five min-max normalised factors with configurable weights) and campaign model M2 (scikit-learn PoissonRegressor exported to JSON); M2 ranks only if it beats R on top-1 hit rate and M1 on MAE.

## Consequences

Transparent baseline plus a learning model without new dependencies; weights are a team choice to approve.

## Alternatives considered

Gradient boosting regressor (less explainable), only M1.
