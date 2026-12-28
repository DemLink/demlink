"""The bundle of ports and configuration that services receive.

This module knows only port interfaces. ``container.py`` fills it with
concrete adapters, and tests fill it with fakes.
"""

from collections.abc import Callable
from dataclasses import dataclass
from secrets import token_hex
from typing import Any

from app.campaign_config import CampaignRulesConfig
from app.config import Settings
from app.ports.agent_trigger import AgentTrigger
from app.ports.auth import Authenticator
from app.ports.clock import Clock
from app.ports.learning_trigger import LearningTrigger
from app.ports.llm import LLMClient
from app.ports.messenger import Messenger
from app.ports.model_store import ModelStore
from app.ports.repositories import Repositories
from app.ports.scheduler import Scheduler
from app.ports.secrets import SecretProvider
from app.recruitment_config import RecruitmentConfig
from app.services.areas import AreaMap, CentreInfo


@dataclass
class Deps:
    """Everything a service needs from the outside world."""

    repos: Repositories
    messenger: Messenger
    scheduler: Scheduler
    agent_trigger: AgentTrigger
    llm: LLMClient
    model_store: ModelStore
    clock: Clock
    secrets: SecretProvider
    authenticator: Authenticator
    config: Settings
    areas: AreaMap
    rules_cfg: dict[str, Any]
    recruitment: RecruitmentConfig
    campaign_rules: CampaignRulesConfig
    learning_trigger: LearningTrigger
    new_id: Callable[[], str] = lambda: token_hex(4)  # simulations use fixed ids

    @property
    def centres(self) -> dict[str, CentreInfo]:
        return self.areas.centres
