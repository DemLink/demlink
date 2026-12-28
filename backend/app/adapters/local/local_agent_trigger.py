"""Local agent triggers: queue a job, run it at once, or ignore it."""

import logging
from collections.abc import Callable

from app.domain.models import WakeUp
from app.ports.clock import Clock
from app.ports.scheduler import Scheduler

logger = logging.getLogger(__name__)


class LocalAgentTrigger:
    """Queues the wake-up for ``tick`` or ``run-scheduler`` to pick up."""

    def __init__(self, scheduler: Scheduler, clock: Clock) -> None:
        self._scheduler = scheduler
        self._clock = clock

    def trigger(self, job: WakeUp) -> None:
        self._scheduler.schedule(job, self._clock.now())


class InlineAgentTrigger:
    """Runs the agent inside the calling process (``AGENT_INLINE=true``)."""

    def __init__(self, wake_up: Callable[[WakeUp], None]) -> None:
        self._wake_up = wake_up

    def trigger(self, job: WakeUp) -> None:
        self._wake_up(job)


class NoopAgentTrigger:
    """Only logs. Used on AWS until the agent function is deployed (S18)."""

    def trigger(self, job: WakeUp) -> None:
        logger.info("Agent trigger ignored: request_id=%s step=%s", job.request_id, job.step)
