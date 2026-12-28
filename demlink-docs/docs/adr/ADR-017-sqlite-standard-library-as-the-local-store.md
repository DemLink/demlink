# ADR-017: SQLite (standard library) as the local store

**Status**: Accepted (approved by Sara, 25 December 2026)

## Context

A local persistent store is needed without new dependencies or servers.

## Decision

Use Python's built-in sqlite3 with one table per entity storing JSON documents plus indexed key columns; a shared repository test suite keeps it equivalent to DynamoDB.

## Consequences

No new dependency, inspectable file; behaviour differences with DynamoDB are caught by the shared suite.

## Alternatives considered

DynamoDB Local in Docker (heavier setup), in-memory only (no persistence).
