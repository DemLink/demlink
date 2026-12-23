# ADR-002: Lambda Function URLs instead of API Gateway

**Status**: Accepted (APPROVED)

## Context

Two HTTP entry points (Staff API, Telegram webhook) on the Free plan.

## Decision

Expose the Staff API and bot webhook through Lambda Function URLs with AuthType NONE; authentication is done in code (Cognito JWT, Telegram secret header).

## Consequences

Simpler and free; no API Gateway features such as usage plans or built-in authorizers; CORS configured on the URL.

## Alternatives considered

API Gateway HTTP API (more configuration, more cost surface).
