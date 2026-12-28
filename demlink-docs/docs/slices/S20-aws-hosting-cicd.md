# S20. AWS hosting, CI/CD and learning job

**Read first**: [11-aws-integration](../11-aws-integration.md) §3, §5, §8 and §10, ADR-006, ADR-012.

## 1. Objective and expected outcome

Host the dashboard on S3 and CloudFront, automate tests and deployment with GitHub Actions, deploy the learning job as a container-image Lambda on a weekly schedule, and prepare the demo stage. When done, merging to main deploys everything, the weekly job can be triggered on demand, and the demo runs entirely on AWS.

## 2. Scope

- SAM: `DashboardBucket` (private), CloudFront distribution with origin access control, default root `index.html`, SPA error routing to `index.html`; `LearningJobFunction` (PackageType Image, `learning/Dockerfile`, timeout 600, memory 1024, `ScheduleV2` weekly, permissions per 11 §4); API CORS updated to the CloudFront URL.
- `learning/Dockerfile` based on the AWS Lambda Python 3.12 base image; installs `learning/requirements.txt`, copies `backend/app` and `learning/`; handler `learning.job.handler`.
- GitHub Actions workflow per 11 §8 (tests and build on pull requests; deploy and dashboard upload on main).
- `/model/retrain` on AWS invokes the learning Lambda asynchronously.
- Demo stage: second bot token in SSM (`/demlink/demo/...`), `sam deploy --config-env demo`, demo seed data.

## 3. Explicit exclusions

New features; OIDC federation for GitHub (later improvement).

## 4. Dependencies and prerequisites

S19. Docker available for M5 (local `sam build` of the image) and in GitHub Actions (ubuntu runners have Docker).

## 5. Components and modules

CloudFront, S3, learning job Lambda, GitHub Actions, demo stage.

## 6. Files and folders

```
template.yaml (update)  samconfig.toml (dev, demo)
learning/Dockerfile
.github/workflows/deploy.yml
docs/runbooks/demo-stage.md
```

## 7. Implementation steps

1. Add hosting resources; deploy; upload `dashboard/dist`; open the CloudFront URL and sign in.
2. Update CORS to the CloudFront origin (plus localhost for development); redeploy.
3. Build and deploy the learning image (`sam build` builds it); invoke once manually; check the report in S3 and the new model version.
4. Workflow: jobs `test` (Python tests, dashboard build) and `deploy` (main only: SAM deploy, `aws s3 sync dashboard/dist s3://<bucket> --delete`, CloudFront invalidation); secrets from GitHub Secrets.
5. Demo stage deploy and seed; set demo bot webhook.
6. Run the demo script once on AWS.

## 8. Interfaces, contracts and data structures

No new contracts. Learning job handler event: `{}` (scheduled) or `{"source": "api"}` (retrain).

## 9. Acceptance criteria

1. Dashboard served over HTTPS from CloudFront; sign-in works; deep links (refresh on `/requests/r-...`) work.
2. A pull request runs tests and the dashboard build; a merge to main deploys automatically.
3. The learning Lambda runs on demand and writes a report and new model versions. The show-up model is put in use if promoted, the campaign model always.
4. The weekly schedule exists with the Addis Ababa timezone.
5. The demo stage works with its own bot and tables.
6. Costs remain at zero beyond credits (Billing checked).

## 10. Test scenarios

CI run on a test pull request; manual checks of each criterion with notes or screenshots.

## 11. Commands

```bash
sam build && sam deploy
aws lambda invoke --function-name <LearningJobFunction> --invocation-type Event /dev/null
sam deploy --config-env demo
```

## 12. Expected test results

CI green on the pull request and on main; manual checks pass.

## 13. Error handling and edge cases

Image too large or slow cold start → reduce dependencies (no matplotlib in the image if plots are not produced there); CloudFront caching old files → invalidation step; failed deploy → automatic CloudFormation rollback.

## 14. Security and safety

Bucket private behind CloudFront; deploy keys only in GitHub Secrets; demo stage uses simulated data only.

## 15. Documentation updates

Runbooks; final URLs (no secrets) in 11.

## 16. Definition of Done

- [ ] Hosting, CI/CD, learning job and demo stage live
- [ ] Demo run once on AWS
- [ ] Common Definition of Done met
