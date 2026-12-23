# ADR-001: Serverless on AWS Lambda

**Status**: Accepted (APPROVED)

## Context

Zero budget, small team, spiky event-driven load (Telegram updates, staff clicks, timers).

## Decision

Run all backend code as AWS Lambda functions.

## Consequences

Zero idle cost and no servers to manage; cold starts and a 15-minute limit; large libraries need container images (learning job).

## Alternatives considered

EC2 server (pays while idle, needs maintenance); containers on ECS (more setup).
