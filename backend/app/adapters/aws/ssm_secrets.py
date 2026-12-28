"""Secrets from the SSM Parameter Store (docs/08-security-safety.md section 4)."""

from app.config import Settings
from app.domain.errors import ConfigError


class SsmSecretProvider:
    """Reads ``/demlink/<stage>/<name>`` once and keeps it while the function is warm."""

    def __init__(self, client: object, stage: str) -> None:
        self._client = client
        self._stage = stage
        self._cache: dict[str, str] = {}

    @classmethod
    def from_settings(cls, settings: Settings) -> "SsmSecretProvider":
        from app.adapters.aws.clients import client

        return cls(client("ssm", settings), settings.stage)

    def get(self, name: str) -> str:
        if name not in self._cache:
            self._cache[name] = self._read(f"/demlink/{self._stage}/{name}")
        return self._cache[name]

    def _read(self, path: str) -> str:
        try:
            return self._client.get_parameter(Name=path, WithDecryption=True)["Parameter"]["Value"]
        except self._client.exceptions.ParameterNotFound:
            raise ConfigError(f"The SSM parameter {path} does not exist") from None
