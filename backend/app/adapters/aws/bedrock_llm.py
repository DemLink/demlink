"""Language model on Amazon Bedrock, called through the Converse API (ADR-008)."""

from app.config import Settings
from app.domain.errors import ConfigError, LLMError


class BedrockLLM:
    """Sends one short prompt and returns the text of the answer."""

    def __init__(self, client: object, model_id: str) -> None:
        self._client = client
        self._model_id = model_id

    @classmethod
    def from_settings(cls, settings: Settings) -> "BedrockLLM":
        from app.adapters.aws.clients import client

        if not settings.bedrock_model_id or settings.bedrock_model_id == "replace-me":
            raise ConfigError("LLM_PROVIDER=bedrock needs BEDROCK_MODEL_ID")
        # A donor waits for the answer, so give up quickly and use the keyword rules.
        bedrock = client(
            "bedrock-runtime",
            settings,
            connect_timeout=3,
            read_timeout=5,
            retries={"total_max_attempts": 1},
        )
        return cls(bedrock, settings.bedrock_model_id)

    def complete_json(self, system: str, user: str, max_tokens: int = 200) -> str:
        try:
            response = self._client.converse(
                modelId=self._model_id,
                system=[{"text": system}],
                messages=[{"role": "user", "content": [{"text": user}]}],
                inferenceConfig={"maxTokens": max_tokens, "temperature": 0},
            )
            blocks = response["output"]["message"]["content"]
            return next(block["text"] for block in blocks if "text" in block)
        except Exception as exc:  # noqa: BLE001 - every provider problem has the same fallback
            # The original message may repeat the prompt, so only its type is kept.
            raise LLMError(f"Bedrock call failed: {type(exc).__name__}") from None
