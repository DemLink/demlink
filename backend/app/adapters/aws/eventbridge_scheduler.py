"""Agent wake-ups as one-time EventBridge schedules (docs/11-aws-integration.md section 5)."""

import logging
from datetime import datetime, timedelta

from app.config import Settings
from app.domain.errors import ConfigError
from app.domain.models import WakeUp
from app.localtime import to_utc
from app.ports.agent_trigger import AgentTrigger
from app.ports.clock import Clock

logger = logging.getLogger(__name__)

_MIN_NOTICE = timedelta(minutes=1)


class EventBridgeScheduler:
    """Creates schedules that delete themselves after they ran.

    The name contains the request, the step and the minute. Planning the same
    step twice therefore creates one schedule.
    """

    def __init__(
        self,
        client: object,
        stage: str,
        function_arn: str,
        role_arn: str,
        agent_trigger: AgentTrigger,
        clock: Clock,
    ) -> None:
        self._client = client
        self._stage = stage
        self._function_arn = function_arn
        self._role_arn = role_arn
        self._agent_trigger = agent_trigger
        self._clock = clock

    @classmethod
    def from_settings(
        cls, settings: Settings, agent_trigger: AgentTrigger, clock: Clock
    ) -> "EventBridgeScheduler":
        from app.adapters.aws.clients import client

        if not settings.agent_function_arn or not settings.scheduler_role_arn:
            raise ConfigError(
                "SCHEDULER=eventbridge needs AGENT_FUNCTION_ARN and SCHEDULER_ROLE_ARN"
            )
        return cls(
            client("scheduler", settings),
            settings.stage,
            settings.agent_function_arn,
            settings.scheduler_role_arn,
            agent_trigger,
            clock,
        )

    def schedule(self, job: WakeUp, at: datetime) -> str:
        """Plan ``job`` and return the schedule name.

        A job that is already due starts now. AWS plans by the minute, so a job
        due within a minute runs a minute from now. It must not start early,
        because a check that comes too early only plans itself again.
        """
        now = to_utc(self._clock.now())
        at = to_utc(at)
        if at <= now and self._start_now(job):
            return job.token
        at = max(at, now + _MIN_NOTICE)
        name = f"{self._prefix(job.request_id)}{job.step}-{int(at.timestamp() // 60)}"
        try:
            self._client.create_schedule(
                Name=name,
                ScheduleExpression=f"at({at:%Y-%m-%dT%H:%M:%S})",
                ScheduleExpressionTimezone="UTC",
                FlexibleTimeWindow={"Mode": "OFF"},
                ActionAfterCompletion="DELETE",
                Target={
                    "Arn": self._function_arn,
                    "RoleArn": self._role_arn,
                    "Input": job.model_dump_json(),
                },
            )
        except self._client.exceptions.ConflictException:
            logger.debug("Schedule exists already name=%s", name)
        return name

    def cancel_for_request(self, request_id: str) -> int:
        """Delete all schedules of a request that have not run yet."""
        deleted = 0
        pages = self._client.get_paginator("list_schedules").paginate(
            NamePrefix=self._prefix(request_id)
        )
        names = [schedule["Name"] for page in pages for schedule in page["Schedules"]]
        for name in names:
            try:
                self._client.delete_schedule(Name=name)
                deleted += 1
            except self._client.exceptions.ResourceNotFoundException:
                logger.debug("Schedule ran in the meantime name=%s", name)
        return deleted

    def _start_now(self, job: WakeUp) -> bool:
        try:
            self._agent_trigger.trigger(job)
        except Exception:  # noqa: BLE001 - a schedule is the second way to start the agent
            logger.exception("Agent could not be started request_id=%s", job.request_id)
            return False
        return True

    def _prefix(self, request_id: str) -> str:
        return f"dl-{self._stage}-{request_id}-"
