# S19. AWS agent, Scheduler and Bedrock

**Read first**: [11-aws-integration](../11-aws-integration.md) §4, §5 and §7, [07-agent](../07-agent.md) §3 and §8, [06-ai-ml](../06-ai-ml.md) §4.6, ADR-008, ADR-010, ADR-011.

## 1. Objective and expected outcome

Deploy the agent Lambda, implement the EventBridge Scheduler adapter and the Lambda agent trigger, enable Bedrock for interpretation and explanations, and run a full urgent request on AWS. When done, an urgent request created in the dashboard is approved, waves go out to phones, replies are interpreted, and the request reaches Booked with reconfirmation scheduled, all on AWS.

## 2. Scope

- SAM: `AgentFunction` (`app.agent.run.handler`, timeout 120 s), `SchedulerInvokeRole` (trust `scheduler.amazonaws.com`, permission `lambda:InvokeFunction` on the agent), agent permissions (`scheduler:CreateSchedule`, `scheduler:DeleteSchedule`, `scheduler:ListSchedules`, `iam:PassRole` on the role), `bedrock:InvokeModel` for the agent and webhook, `lambda:InvokeFunction` on the agent for API and webhook.
- `adapters/aws/eventbridge_scheduler.py`: schedule names per 11 §5, `ConflictException` treated as success, `cancel_for_request` by name prefix.
- `adapters/aws/lambda_agent_trigger.py`: async invoke (`InvocationType="Event"`).
- Bedrock: enable model access in the console (human), set `BEDROCK_MODEL_ID`; run `eval_classifier.py --provider bedrock` and record accuracy.
- `agent/run.py` handler parses the event (direct invoke or Scheduler input) into `WakeUp`.

## 3. Explicit exclusions

Dashboard hosting, CI/CD, learning job container (S20).

## 4. Dependencies and prerequisites

S18. OQ-13 model available in the Region.

## 5. Components and modules

Agent Lambda, Scheduler adapter, Lambda trigger, Bedrock adapter (from S09), IAM.

## 6. Files and folders

```
template.yaml (update)
backend/app/adapters/aws/{eventbridge_scheduler,lambda_agent_trigger}.py
tests/unit/test_eventbridge_adapter.py  tests/unit/test_agent_handler.py
tests/external/test_aws_agent_flow.py (marker aws)
```

## 7. Implementation steps

1. Template updates and deploy.
2. Scheduler adapter: `create_schedule(Name, ScheduleExpression=f"at({utc:%Y-%m-%dT%H:%M:%S})", ScheduleExpressionTimezone="UTC", FlexibleTimeWindow={"Mode": "OFF"}, ActionAfterCompletion="DELETE", Target={"Arn": agent_arn, "RoleArn": role_arn, "Input": json})`. If `at` is in the past or within 1 minute, use the agent trigger instead ([PROPOSED]).
3. Unit tests with a stubbed boto3 client (botocore `Stubber`, part of boto3's dependency botocore, no new package).
4. Lambda trigger adapter and handler parsing tests.
5. Switch Lambdas to `SCHEDULER=eventbridge`, `LLM_PROVIDER=bedrock`, real agent trigger.
6. Live test: create urgent O- request for 2 units, approve, team phones answer (one typed reply), confirm Booked, check schedules in the console, check reconfirmation messages at the scheduled time (use a near deadline for the test).
7. Classifier accuracy with Bedrock on the fixture; record the result.

## 8. Interfaces, contracts and data structures

Scheduler and AgentTrigger ports (05 §5.2); WakeUp JSON as the schedule input.

## 9. Acceptance criteria

1. Live urgent request reaches Booked on AWS.
2. Schedules are created, fire, and delete themselves; duplicates are ignored.
3. Cancelling a request deletes its pending schedules.
4. Typed replies are interpreted by Bedrock; with Bedrock disabled (wrong model ID) the keyword fallback still works.
5. Classifier accuracy recorded (target above 85%).
6. Costs after the test day checked in Billing (report the figure).

## 10. Test scenarios

Unit: schedule request shape; conflict handling; past time → trigger; cancel by prefix; handler parses both event shapes. AWS (manual): live flow above.

## 11. Commands

```bash
sam build && sam deploy
pytest tests/unit/test_eventbridge_adapter.py tests/unit/test_agent_handler.py -q
python -m learning.eval_classifier --provider bedrock
pytest -m aws tests/external/test_aws_agent_flow.py -q
```

## 12. Expected test results

Unit tests pass; live flow observed and described in the report with decision log output.

## 13. Error handling and edge cases

Lambda async retries (up to 2) → idempotent tools; Scheduler target failure → CloudWatch error; Bedrock throttling → fallback.

## 14. Security and safety

`iam:PassRole` limited to the scheduler role; Bedrock permission limited to the chosen model; rate limit on typed replies active.

## 15. Documentation updates

Record model ID, classifier accuracy and test costs in 11 and the report.

## 16. Definition of Done

- [ ] Agent, Scheduler and Bedrock live on AWS
- [ ] Live urgent request verified
- [ ] Common Definition of Done met
