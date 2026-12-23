"""Dependency container and adapter wiring for DemLink.

This is the only module allowed to import concrete adapters and map
``Settings`` values to port implementations. Adapters belonging to later
slices raise ``NotImplementedError`` naming the slice that provides them.
"""

from dataclasses import dataclass
from typing import Any

from app.adapters.local.clocks import AcceleratedClock, SystemClock
from app.adapters.local.local_agent_trigger import LocalAgentTrigger
from app.adapters.local.local_scheduler import LocalScheduler
from app.adapters.local.sqlite_store import SqliteStore
from app.config import Settings
from app.ports.agent_trigger import AgentTrigger
from app.ports.clock import Clock
from app.ports.llm import LLMClient
from app.ports.messenger import Messenger
from app.ports.model_store import ModelStore
from app.ports.repositories import Repositories
from app.ports.scheduler import Scheduler
from app.ports.secrets import SecretProvider


@dataclass
class Deps:
    """Wired dependencies shared by entry points, services, and the agent."""

    repos: Repositories
    messenger: Messenger
    scheduler: Scheduler
    agent_trigger: AgentTrigger
    llm: LLMClient
    model_store: ModelStore
    clock: Clock
    secrets: SecretProvider
    config: Settings
    areas: dict[str, Any]
    centres: dict[str, Any]


def build_clock(settings: Settings) -> Clock:
    """Instantiate the configured Clock adapter."""
    if settings.clock == "system":
        return SystemClock()
    if settings.clock == "accelerated":
        return AcceleratedClock()
    raise NotImplementedError(f"Unsupported clock adapter: {settings.clock}")


def build_sqlite_store(settings: Settings, clock: Clock) -> SqliteStore:
    """Create a ``SqliteStore`` and ensure its schema exists."""
    store = SqliteStore(settings.sqlite_path, clock)
    store.create_schema()
    return store


def build_deps(settings: Settings) -> Deps:
    """Build all adapters for ``settings``.

    S02 wires ``CLOCK``, ``STORE=sqlite``, ``SCHEDULER=local``, and
    ``AGENT_TRIGGER=local``. Remaining ports are added in later slices.
    """
    clock = build_clock(settings)

    if settings.store == "sqlite":
        store = build_sqlite_store(settings, clock)
    elif settings.store == "dynamodb":
        raise NotImplementedError("DynamoDB store adapter is available from S17")
    else:
        raise NotImplementedError(f"Unsupported store adapter: {settings.store}")

    if settings.scheduler == "local":
        scheduler: Scheduler = LocalScheduler(store.conn, store.lock)
    elif settings.scheduler == "eventbridge":
        raise NotImplementedError("EventBridge scheduler adapter is available from S19")
    else:
        raise NotImplementedError(f"Unsupported scheduler adapter: {settings.scheduler}")

    if settings.agent_trigger == "local":
        agent_trigger: AgentTrigger = LocalAgentTrigger(scheduler, clock)
    elif settings.agent_trigger == "lambda":
        raise NotImplementedError("Lambda agent trigger adapter is available from S19")
    else:
        raise NotImplementedError(f"Unsupported agent_trigger adapter: {settings.agent_trigger}")

    raise NotImplementedError(
        "Full Deps wiring requires Messenger (S05), LLM (S09), ModelStore (S10), and Secrets (S18)"
    )
