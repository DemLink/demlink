"""Wiring: turns ``Settings`` into concrete adapters.

This is the only module that chooses adapters. AWS adapters are imported only
when selected, so local use never loads boto3.
"""

from pathlib import Path

from app.adapters.local.clocks import AcceleratedClock, SystemClock
from app.adapters.local.console_messenger import ConsoleMessenger
from app.adapters.local.dev_auth import DevAuth
from app.adapters.local.env_secrets import EnvSecretProvider
from app.adapters.local.fake_llm import FakeLLM
from app.adapters.local.file_model_store import FileModelStore
from app.adapters.local.local_agent_trigger import (
    InlineAgentTrigger,
    LocalAgentTrigger,
    NoopAgentTrigger,
)
from app.adapters.local.local_learning_trigger import LocalLearningTrigger
from app.adapters.local.local_scheduler import LocalScheduler
from app.adapters.local.sqlite_store import SqliteStore
from app.campaign_config import load_campaign_rules
from app.config import Settings
from app.deps import Deps
from app.domain.errors import ConfigError
from app.domain.models import WakeUp
from app.ports.agent_trigger import AgentTrigger
from app.ports.auth import Authenticator
from app.ports.clock import Clock
from app.ports.learning_trigger import LearningTrigger
from app.ports.llm import LLMClient
from app.ports.messenger import Messenger
from app.ports.model_store import ModelStore
from app.ports.scheduler import Scheduler
from app.ports.secrets import SecretProvider
from app.recruitment_config import load_recruitment_config
from app.rules import load_rules_config
from app.services.areas import load_area_map

CLOCK_FILE_NAME = "clock.json"

__all__ = ["Deps", "build_clock", "build_deps", "build_sqlite_store", "clock_file"]


def clock_file(settings: Settings) -> Path:
    """Shared anchor of the accelerated clock, next to the database."""
    return Path(settings.sqlite_path).parent / CLOCK_FILE_NAME


def build_clock(settings: Settings) -> Clock:
    if settings.clock == "accelerated":
        if settings.sqlite_path == ":memory:":
            return AcceleratedClock(settings.clock_factor)
        return AcceleratedClock.shared(settings.clock_factor, clock_file(settings))
    return SystemClock()


def build_sqlite_store(
    settings: Settings, clock: Clock, copy_from: Path | None = None
) -> SqliteStore:
    """Open the local database and create missing tables."""
    store = SqliteStore(settings.sqlite_path, clock)
    if copy_from:
        store.database.load_copy_of(copy_from)
    store.create_schema()
    return store


def build_deps(
    settings: Settings,
    clock: Clock | None = None,
    messenger: Messenger | None = None,
    copy_from: Path | None = None,
) -> Deps:
    """Build every adapter that ``settings`` selects.

    The other arguments are for tests and simulations: ``clock`` and
    ``messenger`` replace the configured ones, and ``copy_from`` fills the
    (in-memory) database with the data of an existing file.
    """
    clock = clock or build_clock(settings)
    secrets = _build_secrets(settings)
    sqlite = build_sqlite_store(settings, clock, copy_from) if settings.store == "sqlite" else None
    if sqlite:
        repos = sqlite.repositories
    else:
        from app.adapters.aws.dynamodb_store import build_dynamodb_repositories

        repos = build_dynamodb_repositories(settings, clock)
    scheduler, agent_trigger = _build_agent_wiring(settings, sqlite, clock)

    deps = Deps(
        repos=repos,
        messenger=messenger or _build_messenger(settings, secrets),
        scheduler=scheduler,
        agent_trigger=agent_trigger,
        llm=_build_llm(settings),
        model_store=_build_model_store(settings, clock),
        clock=clock,
        secrets=secrets,
        authenticator=_build_authenticator(settings),
        config=settings,
        areas=load_area_map(),
        rules_cfg=load_rules_config(),
        recruitment=load_recruitment_config(),
        campaign_rules=load_campaign_rules(),
        learning_trigger=_build_learning_trigger(settings),
    )
    if isinstance(deps.learning_trigger, LocalLearningTrigger):
        deps.learning_trigger.connect(deps)
    if settings.agent_inline:
        deps.agent_trigger = _inline_trigger(deps)
    return deps


def _inline_trigger(deps: Deps) -> AgentTrigger:
    from app.agent.policy import wake_up

    def run(job: WakeUp) -> None:
        wake_up(job, deps)

    return InlineAgentTrigger(run)


def _build_secrets(settings: Settings) -> SecretProvider:
    if settings.secrets_provider == "ssm":
        from app.adapters.aws.ssm_secrets import SsmSecretProvider

        return SsmSecretProvider.from_settings(settings)
    return EnvSecretProvider(settings)


def _build_agent_wiring(
    settings: Settings, sqlite: SqliteStore | None, clock: Clock
) -> tuple[Scheduler, AgentTrigger]:
    """The two ways to start the agent: later and now.

    Locally "now" is a job in the local queue. On AWS it is the other way
    round: a scheduled job that is already due uses the trigger.
    """
    if settings.scheduler == "local":
        # The job queue is a local file, also while the data is in DynamoDB.
        sqlite = sqlite or build_sqlite_store(settings, clock)
        scheduler = LocalScheduler(sqlite.database)
        if settings.agent_trigger == "local":
            return scheduler, LocalAgentTrigger(scheduler, clock)
        return scheduler, _build_direct_trigger(settings)

    from app.adapters.aws.eventbridge_scheduler import EventBridgeScheduler

    if settings.agent_trigger == "local":
        raise ConfigError("SCHEDULER=eventbridge needs AGENT_TRIGGER=lambda or noop")
    trigger = _build_direct_trigger(settings)
    return EventBridgeScheduler.from_settings(settings, trigger, clock), trigger


def _build_direct_trigger(settings: Settings) -> AgentTrigger:
    if settings.agent_trigger == "noop":
        return NoopAgentTrigger()
    from app.adapters.aws.lambda_agent_trigger import LambdaAgentTrigger

    return LambdaAgentTrigger.from_settings(settings)


def _build_learning_trigger(settings: Settings) -> LearningTrigger:
    if settings.agent_trigger == "lambda":
        from app.adapters.aws.lambda_learning_trigger import LambdaLearningTrigger

        return LambdaLearningTrigger.from_settings(settings)
    return LocalLearningTrigger()


def _build_messenger(settings: Settings, secrets: SecretProvider) -> Messenger:
    if settings.messenger == "telegram":
        from app.adapters.telegram.client import TelegramMessenger

        return TelegramMessenger(secrets.get("telegram_token"))
    return ConsoleMessenger()


def _build_llm(settings: Settings) -> LLMClient:
    if settings.llm_provider == "bedrock":
        from app.adapters.aws.bedrock_llm import BedrockLLM

        return BedrockLLM.from_settings(settings)
    return FakeLLM()


def _build_model_store(settings: Settings, clock: Clock) -> ModelStore:
    if settings.model_store == "s3":
        from app.adapters.aws.s3_model_store import S3ModelStore

        return S3ModelStore.from_settings(settings, clock)
    return FileModelStore(settings.model_dir, clock)


def _build_authenticator(settings: Settings) -> Authenticator:
    if settings.auth_mode == "cognito":
        from app.adapters.aws.cognito_auth import CognitoAuthenticator

        return CognitoAuthenticator.from_settings(settings)
    return DevAuth(settings.stage)
