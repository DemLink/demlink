"""Starts the agent in its own Lambda function, without waiting for it."""

from app.config import Settings
from app.domain.errors import ConfigError
from app.domain.models import WakeUp


class LambdaAgentTrigger:
    def __init__(self, client: object, function_arn: str) -> None:
        self._client = client
        self._function_arn = function_arn

    @classmethod
    def from_settings(cls, settings: Settings) -> "LambdaAgentTrigger":
        from app.adapters.aws.clients import client

        if not settings.agent_function_arn:
            raise ConfigError("AGENT_TRIGGER=lambda needs AGENT_FUNCTION_ARN")
        return cls(client("lambda", settings), settings.agent_function_arn)

    def trigger(self, job: WakeUp) -> None:
        self._client.invoke(
            FunctionName=self._function_arn,
            InvocationType="Event",
            Payload=job.model_dump_json().encode(),
        )
