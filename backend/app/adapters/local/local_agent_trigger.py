"""Local AgentTrigger adapter that queues an immediate wake-up job."""

from app.domain.models import WakeUp
from app.ports.clock import Clock
from app.ports.scheduler import Scheduler


class LocalAgentTrigger:
    """Schedules the wake-up at ``clock.now()`` for immediate execution."""

    def __init__(self, scheduler: Scheduler, clock: Clock) -> None:
        self._scheduler = scheduler
        self._clock = clock

    def trigger(self, job: WakeUp) -> None:
        self._scheduler.schedule(job, self._clock.now())
