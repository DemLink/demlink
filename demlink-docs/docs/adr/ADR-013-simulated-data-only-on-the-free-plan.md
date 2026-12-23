# ADR-013: Simulated data only on the Free plan

**Status**: Accepted (APPROVED)

## Context

The AWS Free plan is not intended for sensitive data; no pilot approval exists.

## Decision

Use a donor simulator for all data; label results as simulated.

## Consequences

Safe and reproducible; model accuracy proves the mechanism, not real-world performance.

## Alternatives considered

Real donor data (not allowed).
