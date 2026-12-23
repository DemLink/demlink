# Implementation slices

Each slice is a self-contained unit of work that can be implemented, tested and accepted on its own. Order and dependencies: [12-roadmap.md](../12-roadmap.md).

| Slice | Name | Depends on |
| --- | --- | --- |
| [S01](S01-project-skeleton.md) | Project skeleton, domain model and ports | - |
| [S02](S02-local-store.md) | Local data store and clocks | S01 |
| [S03](S03-rules-compatibility.md) | Eligibility rules, compatibility, areas and buffer | S02 |
| [S04](S04-simulator-seed.md) | Donor simulator and seed data | S02 (S03 for eligibility in generated history) |
| [S05](S05-telegram-registration.md) | Telegram channel and registration | S03 |
| [S06](S06-staff-api-core.md) | Staff API core | S02, S03 |
| [S07](S07-ranking-waves.md) | Ranking, mixed waves and sending | S03, S04, S06 |
| [S08](S08-responses-booking.md) | Donor responses, booking and outcomes | S05, S07 |
| [S09](S09-llm-interpretation.md) | LLM response interpretation and explanations | S08 |
| [S10](S10-showup-model.md) | Show-up model training and evaluation | S04, S07 |
| [S11](S11-agent-orchestrator.md) | Agent orchestrator | S07, S08, S10 (S09 optional) |
| [S12](S12-location-recommendation.md) | Donation location recommendation | S04, S10 |
| [S13](S13-dashboard-core.md) | Dashboard core | S06 |
| [S14](S14-dashboard-ops.md) | Dashboard operations and recommendations | S11, S12, S13 |
| [S15](S15-learning-job.md) | Weekly learning job and forecasting | S10, S12 |
| [S16](S16-evaluation-e2e.md) | Evaluation harness and local end-to-end | S09, S11, S14, S15 |
| [S17](S17-aws-foundation.md) | AWS foundation | S16 |
| [S18](S18-aws-api-bot-auth.md) | AWS API, bot webhook and Cognito | S17 |
| [S19](S19-aws-agent-scheduler-bedrock.md) | AWS agent, Scheduler and Bedrock | S18 |
| [S20](S20-aws-hosting-cicd.md) | AWS hosting, CI/CD and learning job | S19 |

## Structure of every slice file

1. Objective and expected outcome
2. Scope
3. Explicit exclusions
4. Dependencies and prerequisites
5. Components and modules involved
6. Files and folders
7. Step-by-step implementation instructions
8. Interfaces, contracts and data structures
9. Acceptance criteria
10. Unit and integration test scenarios
11. Commands
12. Expected test results
13. Error handling and edge cases
14. Security and safety considerations
15. Documentation updates required
16. Definition of Done

Every slice also has a "Read first" list. Coding agents follow [AGENTS.md](../../AGENTS.md).

## Common Definition of Done (applies to every slice, in addition to the slice's own list)

- [ ] Plan approved by a human before coding.
- [ ] Only in-scope files changed; no new dependencies beyond the approved stack.
- [ ] All tests listed in the slice exist and pass; the full default suite (`pytest -q`) passes; real output pasted in the report.
- [ ] No secrets, tokens or real personal data in code, fixtures or logs.
- [ ] Core code imports no adapter, boto3, requests or FastAPI (architecture rule 1).
- [ ] Documentation updated where behaviour or interfaces changed.
- [ ] Completion report written using the AGENTS.md template.
