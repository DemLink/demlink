"""EventBridge schedules (docs/11-aws-integration.md section 5), without AWS."""

from datetime import timedelta

import boto3
import pytest
from botocore.stub import Stubber

from app.adapters.aws.eventbridge_scheduler import EventBridgeScheduler
from app.domain.models import WakeUp
from app.localtime import LOCAL_TZ

JOB = WakeUp(request_id="r-1a2b3c4d", step="reconfirm_timeout", token="t")
CREATED = {"ScheduleArn": "arn:schedule"}


class RecordingTrigger:
    def __init__(self) -> None:
        self.jobs: list[WakeUp] = []
        self.broken = False

    def trigger(self, job: WakeUp) -> None:
        if self.broken:
            raise RuntimeError("Lambda is not available")
        self.jobs.append(job)


@pytest.fixture
def trigger() -> RecordingTrigger:
    return RecordingTrigger()


@pytest.fixture
def stub(monkeypatch) -> Stubber:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    stubber = Stubber(boto3.client("scheduler", region_name="eu-west-1"))
    stubber.activate()
    return stubber


@pytest.fixture
def scheduler(stub, trigger, clock) -> EventBridgeScheduler:
    return EventBridgeScheduler(stub.client, "demo", "arn:agent", "arn:role", trigger, clock)


def expected_request(at) -> dict:
    return {
        "Name": f"dl-demo-r-1a2b3c4d-reconfirm_timeout-{int(at.timestamp() // 60)}",
        "ScheduleExpression": f"at({at:%Y-%m-%dT%H:%M:%S})",
        "ScheduleExpressionTimezone": "UTC",
        "FlexibleTimeWindow": {"Mode": "OFF"},
        "ActionAfterCompletion": "DELETE",
        "Target": {"Arn": "arn:agent", "RoleArn": "arn:role", "Input": JOB.model_dump_json()},
    }


def test_schedule_is_in_utc_and_runs_once(scheduler, stub, clock, trigger) -> None:
    at = clock.now() + timedelta(hours=2)
    stub.add_response("create_schedule", CREATED, expected_request(at))
    name = scheduler.schedule(JOB, at.astimezone(LOCAL_TZ))
    assert len(name) <= 64  # limit of AWS, here with the longest step and stage
    stub.assert_no_pending_responses()
    assert trigger.jobs == []


def test_same_step_and_minute_is_planned_once(scheduler, stub, clock) -> None:
    at = clock.now() + timedelta(hours=2)
    stub.add_response("create_schedule", CREATED)
    stub.add_client_error("create_schedule", "ConflictException")
    assert scheduler.schedule(JOB, at) == scheduler.schedule(JOB, at + timedelta(seconds=20))


def test_job_that_is_due_starts_at_once(scheduler, stub, clock, trigger) -> None:
    scheduler.schedule(JOB, clock.now())
    scheduler.schedule(JOB, clock.now() - timedelta(hours=1))
    assert trigger.jobs == [JOB, JOB]
    stub.assert_no_pending_responses()


def test_job_within_a_minute_never_starts_early(scheduler, stub, clock, trigger) -> None:
    one_minute = clock.now() + timedelta(minutes=1)
    stub.add_response("create_schedule", CREATED, expected_request(one_minute))
    scheduler.schedule(JOB, clock.now() + timedelta(seconds=10))
    stub.assert_no_pending_responses()
    assert trigger.jobs == []


def test_schedule_replaces_a_trigger_that_fails(scheduler, stub, clock, trigger) -> None:
    trigger.broken = True
    one_minute = clock.now() + timedelta(minutes=1)
    stub.add_response("create_schedule", CREATED, expected_request(one_minute))
    scheduler.schedule(JOB, clock.now())
    stub.assert_no_pending_responses()


def test_cancel_deletes_only_schedules_of_the_request(scheduler, stub) -> None:
    prefix = "dl-demo-r-1a2b3c4d-"
    first = {"Schedules": [{"Name": f"{prefix}check-1"}], "NextToken": "more"}
    second = {"Schedules": [{"Name": f"{prefix}check-2"}, {"Name": f"{prefix}reconfirm-3"}]}
    stub.add_response("list_schedules", first, {"NamePrefix": prefix})
    stub.add_response("list_schedules", second, {"NamePrefix": prefix, "NextToken": "more"})
    stub.add_response("delete_schedule", {}, {"Name": f"{prefix}check-1"})
    stub.add_client_error("delete_schedule", "ResourceNotFoundException")  # it ran just now
    stub.add_response("delete_schedule", {}, {"Name": f"{prefix}reconfirm-3"})
    assert scheduler.cancel_for_request("r-1a2b3c4d") == 2
    stub.assert_no_pending_responses()
