# ADR-021: Development authentication stub for local use

**Status**: Accepted (approved by Sara, 25 December 2026)

## Context

Cognito is an AWS service; local dashboard and API need roles.

## Decision

DevAuth reads X-Dev-User (user and groups) and works only when STAGE=local and AUTH_MODE=dev; the dashboard has a matching dev mode.

## Consequences

Full role testing offline; strict guard prevents use outside local.

## Alternatives considered

Creating Cognito early (blocks local-first).
