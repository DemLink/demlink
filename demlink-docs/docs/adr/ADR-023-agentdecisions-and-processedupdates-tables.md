# ADR-023: AgentDecisions and ProcessedUpdates tables

**Status**: Accepted (approved by Sara, 25 December 2026)

## Context

The guide requires a staff-visible decision log and Telegram update de-duplication but its six tables have no place for them.

## Decision

Add AgentDecisions (request_id + decided_at) and ProcessedUpdates (update_id, TTL 7 days).

## Consequences

Two more tables (still within free capacity); auditability and idempotency become implementable.

## Alternatives considered

Embedding the log in the request item (size limits, contention).
