# ADR-019: Local scheduler with a due-jobs table and accelerated clock

**Status**: Accepted (approved by Sara, 25 December 2026)

## Context

Agent wake-ups must work locally and demos need hours compressed into minutes.

## Decision

LocalScheduler stores jobs in SQLite; cli tick / run-scheduler executes due jobs; Clock port with FakeClock (tests) and AcceleratedClock (demos).

## Consequences

Same agent code locally and on AWS; time-dependent tests are deterministic.

## Alternatives considered

Background threads with sleep (non-deterministic), real waiting (slow).
