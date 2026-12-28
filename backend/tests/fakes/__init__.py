"""Test doubles. They live in the local adapters because simulations use them too."""

from app.adapters.local.console_messenger import RecordingMessenger
from app.adapters.local.fake_donor import FakeDonorDriver
from app.adapters.local.fake_llm import FakeLLM

__all__ = ["FakeDonorDriver", "FakeLLM", "RecordingMessenger"]
