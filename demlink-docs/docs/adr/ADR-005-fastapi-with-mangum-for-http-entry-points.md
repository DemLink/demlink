# ADR-005: FastAPI with Mangum for HTTP entry points

**Status**: Accepted (APPROVED)

## Context

Python backend on Lambda with DynamoDB; team asked whether Django could be used.

## Decision

Use FastAPI for the Staff API and webhook, adapted to Lambda with Mangum; the agent and learning job are plain handlers.

## Consequences

Light, typed, automatic OpenAPI docs; runs locally with uvicorn. Django was rejected because its ORM and auth assume a relational database and its own users, which do not fit DynamoDB and Cognito.

## Alternatives considered

Django, Flask.
