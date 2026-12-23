# ADR-009: Logistic regression show-up model with JSON export and pure-Python inference

**Status**: Accepted (APPROVED)

## Context

Small data, need for explanations, no serving budget.

## Decision

Train scikit-learn logistic regression (with scaling); export means, scales, weights and bias to JSON; score in pure Python inside the agent.

## Consequences

Explainable, fast, no scikit-learn in request-path Lambdas, no SageMaker cost; limited model capacity.

## Alternatives considered

Gradient boosting (less explainable, heavier), SageMaker endpoint (cost).
