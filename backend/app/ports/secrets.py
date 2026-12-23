"""Secret provider port interface (env vars locally, SSM on AWS)."""

from typing import Protocol


class SecretProvider(Protocol):
    def get(self, name: str) -> str: ...
