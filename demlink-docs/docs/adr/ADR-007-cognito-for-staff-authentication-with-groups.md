# ADR-007: Cognito for staff authentication with groups

**Status**: Accepted (APPROVED)

## Context

Staff login with roles; no public sign-up.

## Decision

Use a Cognito user pool, app client without secret, groups bank_staff and hospital_staff; the API verifies ID tokens via JWKS.

## Consequences

Managed, free at small scale; local development needs a stand-in (ADR-021).

## Alternatives considered

Custom auth (security risk), third-party identity provider.
