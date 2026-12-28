"""Creating and starting agent wake-ups."""

import logging
from datetime import datetime
from typing import Literal

from app.deps import Deps
from app.domain.models import WakeUp

logger = logging.getLogger(__name__)

Step = Literal["propose", "check", "reconfirm", "reconfirm_timeout", "promote"]


def make_job(request_id: str, step: Step, at: datetime) -> WakeUp:
    """Two jobs for the same step and minute share a token, so only one is kept."""
    token = f"{request_id}:{step}:{int(at.timestamp() // 60)}"
    return WakeUp(request_id=request_id, step=step, token=token)


def trigger_agent(request_id: str, step: Step, deps: Deps) -> None:
    """Wake the agent now. If that fails, the scheduler takes the job.

    The caller has already saved its change, so a failed trigger must not turn
    into an error for the donor or the staff member.
    """
    now = deps.clock.now()
    job = make_job(request_id, step, now)
    try:
        deps.agent_trigger.trigger(job)
    except Exception:  # noqa: BLE001 - see docstring
        logger.exception("Agent trigger failed request_id=%s step=%s", request_id, step)
        deps.scheduler.schedule(job, now)
