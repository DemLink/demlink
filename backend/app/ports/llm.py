"""LLM client port interface for structured text completion."""

from typing import Protocol


class LLMClient(Protocol):
    def complete_json(self, system: str, user: str, max_tokens: int = 200) -> str: ...
