# ADR-012: AWS SAM and GitHub Actions for infrastructure and delivery

**Status**: Accepted (APPROVED)

## Context

Repeatable deployments by a team new to AWS.

## Decision

Describe all resources in template.yaml; deploy with sam build and sam deploy; GitHub Actions runs tests on pull requests and deploys main.

## Consequences

One command deploys everything; template grows across slices S17 to S20.

## Alternatives considered

Console click-ops (not repeatable), CDK or Terraform (more to learn).
