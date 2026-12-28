"""Real Amazon Bedrock calls. Needs AWS credentials, AWS_REGION and BEDROCK_MODEL_ID.

Run with ``pytest -m external tests/external/test_bedrock_live.py``.
"""

import pytest

from app.adapters.aws.bedrock_llm import BedrockLLM
from app.config import load_settings
from app.domain.errors import ConfigError
from learning.eval_classifier import evaluate, load_replies

pytestmark = pytest.mark.external


def test_accuracy_target() -> None:
    settings = load_settings()
    if not settings.aws_region:
        pytest.skip("AWS_REGION is not set")
    try:
        llm = BedrockLLM.from_settings(settings)
    except ConfigError as exc:
        pytest.skip(str(exc))
    result = evaluate(llm, load_replies())
    print(result)
    assert result["accuracy"] >= 0.85
