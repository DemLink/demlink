# ADR-003: DynamoDB as the cloud data store

**Status**: Accepted (APPROVED)

## Context

Key-based access patterns, tiny data volume, zero budget.

## Decision

Use DynamoDB tables with provisioned small capacity within the always-free allowance.

## Consequences

No server; scans acceptable at demo size; no joins, so data is denormalised and queries go through the Repositories port.

## Alternatives considered

RDS (instance cost, server); Aurora Serverless (cost).
