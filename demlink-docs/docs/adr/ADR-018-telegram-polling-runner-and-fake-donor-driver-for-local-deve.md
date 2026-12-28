# ADR-018: Telegram polling runner and fake donor driver for local development

**Status**: Accepted (approved by Sara, 25 December 2026)

## Context

Webhooks need a public HTTPS URL; Telegram delivers updates either by webhook or by getUpdates, not both.

## Decision

Locally, use a getUpdates polling runner that feeds the same router, and a fake donor CLI that builds updates without Telegram; the webhook app is used on AWS.

## Consequences

Real-phone testing without a public URL; must delete the webhook before polling with the same bot.

## Alternatives considered

Tunnelling tools (extra dependency and accounts).
