"""Entry point of the agent function on AWS.

Both the staff API and EventBridge Scheduler send the same small payload:
``{"request_id": ..., "step": ..., "token": ...}``.
"""

import logging
from functools import lru_cache

from app.agent.policy import wake_up
from app.config import load_settings
from app.container import build_deps
from app.deps import Deps
from app.domain.models import WakeUp


@lru_cache(maxsize=1)
def get_deps() -> Deps:
    settings = load_settings()
    logging.getLogger().setLevel(settings.log_level)
    return build_deps(settings)


def handler(event: dict, context: object) -> dict:
    """Run one wake-up."""
    wake_up(WakeUp.model_validate(event), get_deps())
    return {"ok": True}
