# ADR-008: Bedrock behind a single swappable LLM module

**Status**: Accepted (APPROVED)

## Context

Typed replies need interpretation; data must stay in AWS; model choice may change; credits are limited.

## Decision

All LLM calls go through the LLMClient port; the AWS adapter uses the Bedrock Converse API with one small in-Region model set by configuration.

## Consequences

Model can be swapped by changing one setting; fake LLM locally; costs paid from credits, so buttons stay primary.

## Alternatives considered

External LLM APIs (data leaves AWS, may train on data).
