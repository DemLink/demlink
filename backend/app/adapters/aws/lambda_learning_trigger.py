"""Starts the learning job in its own Lambda function."""

from app.config import Settings
from app.domain.errors import ConfigError


class LambdaLearningTrigger:
    def __init__(self, client: object, function_name: str | None) -> None:
        self._client = client
        self._function_name = function_name

    @classmethod
    def from_settings(cls, settings: Settings) -> "LambdaLearningTrigger":
        from app.adapters.aws.clients import client

        return cls(client("lambda", settings), settings.learning_function_name)

    def start(self) -> None:
        if not self._function_name:
            raise ConfigError("LEARNING_FUNCTION_NAME is not set")
        self._client.invoke(FunctionName=self._function_name, InvocationType="Event", Payload=b"{}")
