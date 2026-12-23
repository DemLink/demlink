# ADR-015: Confirmation buffer and standby list

**Status**: Accepted (APPROVED)

## Context

Some confirmed donors cancel, do not show up or are deferred.

## Decision

Target confirmations = ceil(units × buffer) with 1.5 normal and 2.0 urgent (later learned, 1.2 to 2.5); extra yes answers become standby; reconfirmation the evening before; standby promoted on cancellation.

## Consequences

More donors contacted than units needed; fewer shortfalls.

## Alternatives considered

Contact exactly as many donors as units.
