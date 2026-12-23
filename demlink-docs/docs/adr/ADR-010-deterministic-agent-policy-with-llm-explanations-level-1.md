# ADR-010: Deterministic agent policy with LLM explanations (Level 1)

**Status**: Accepted (APPROVED)

## Context

Recruitment decisions must be safe, testable and cheap.

## Decision

The agent's decisions are Python policy code calling tools; the LLM only writes explanation sentences. LLM tool-calling (Level 2) is optional and out of the current scope.

## Consequences

Predictable and testable; less 'impressive' than a free-form LLM agent; Level 2 would need its own ADR.

## Alternatives considered

Fully LLM-driven agent (unpredictable, costly, hard to test).
