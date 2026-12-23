# ADR-006: React (Vite) dashboard hosted on S3 and CloudFront

**Status**: Accepted (APPROVED)

## Context

Staff need a web UI; zero budget.

## Decision

Build a static React app with Vite; host on S3 behind CloudFront.

## Consequences

Free, fast; no server rendering; auth handled client-side with Amplify.

## Alternatives considered

Server-rendered pages; Amplify Hosting.
