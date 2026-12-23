# ADR-011: EventBridge Scheduler one-time schedules for agent wake-ups

**Status**: Accepted (APPROVED)

## Context

The agent must wait minutes to hours between checks without running.

## Decision

Each wait is a one-time at() schedule targeting the agent Lambda, deleted after completion; weekly job via a cron schedule.

## Consequences

No idle cost; at-least-once delivery requires idempotent wake-ups; local stand-in needed (ADR-019).

## Alternatives considered

Step Functions wait states; polling loops.
