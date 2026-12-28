"""Bedrock request format, with a stub instead of AWS."""

import pytest

from app.adapters.aws.bedrock_llm import BedrockLLM
from app.config import load_settings
from app.domain.errors import ConfigError, LLMError


class StubBedrock:
    def __init__(self, answer) -> None:
        self.answer = answer
        self.request: dict = {}

    def converse(self, **request) -> dict:
        self.request = request
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_request_and_answer() -> None:
    content = [{"reasoningContent": {}}, {"text": '{"intent": "yes"}'}]
    stub = StubBedrock({"output": {"message": {"content": content}}})
    assert BedrockLLM(stub, "model-x").complete_json("rules", "reply", 50) == '{"intent": "yes"}'
    assert stub.request == {
        "modelId": "model-x",
        "system": [{"text": "rules"}],
        "messages": [{"role": "user", "content": [{"text": "reply"}]}],
        "inferenceConfig": {"maxTokens": 50, "temperature": 0},
    }


@pytest.mark.parametrize(
    "answer", [TimeoutError("private text"), {}, {"output": {"message": {"content": []}}}]
)
def test_every_failure_is_an_llm_error(answer) -> None:
    with pytest.raises(LLMError) as error:
        BedrockLLM(StubBedrock(answer), "model-x").complete_json("s", "u")
    assert "private text" not in str(error.value)


def test_model_id_is_required() -> None:
    settings = load_settings({"LLM_PROVIDER": "bedrock", "AWS_REGION": "eu-west-1"})
    with pytest.raises(ConfigError):
        BedrockLLM.from_settings(settings)
