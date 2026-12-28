# ADR-016: Ports and adapters for local-first development

**Status**: Accepted (approved by Sara, 25 December 2026)

## Context

The team decided to build and test locally before using AWS; the guide's code called boto3 directly from business logic.

## Decision

Core services depend only on port interfaces (Repositories, Messenger, Scheduler, LLMClient, ModelStore, Clock, Authenticator, AgentTrigger, SecretProvider); adapters for local and AWS are chosen in container.py.

## Consequences

AWS not needed until S17; tests run offline; a little more code (interfaces and two adapters per port).

## Alternatives considered

Use AWS from day one (guide), mocking libraries for AWS.
