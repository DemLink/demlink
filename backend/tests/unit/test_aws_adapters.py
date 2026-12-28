"""Small AWS adapters, checked against stubbed boto3 clients. Nothing reaches AWS."""

import boto3
import pytest
from botocore.stub import Stubber

from app.adapters.aws.lambda_agent_trigger import LambdaAgentTrigger
from app.adapters.aws.lambda_learning_trigger import LambdaLearningTrigger
from app.adapters.aws.ssm_secrets import SsmSecretProvider
from app.config import load_settings
from app.container import build_deps
from app.domain.errors import ConfigError
from app.domain.models import WakeUp

JOB = WakeUp(request_id="r-1", step="check", token="r-1:check:1")


@pytest.fixture
def aws(monkeypatch):
    """Factory for a stubbed client: ``client, stub = aws("ssm")``."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")

    def make(service: str):
        client = boto3.client(service, region_name="eu-west-1")
        stub = Stubber(client)
        stub.activate()
        return client, stub

    return make


def test_secret_is_read_once_per_cold_start(aws) -> None:
    client, stub = aws("ssm")
    stub.add_response(
        "get_parameter",
        {"Parameter": {"Value": "s3cret"}},
        {"Name": "/demlink/dev/telegram_secret", "WithDecryption": True},
    )
    secrets = SsmSecretProvider(client, "dev")
    assert [secrets.get("telegram_secret") for _ in range(2)] == ["s3cret", "s3cret"]
    stub.assert_no_pending_responses()


def test_missing_secret_is_named(aws) -> None:
    client, stub = aws("ssm")
    stub.add_client_error("get_parameter", "ParameterNotFound")
    with pytest.raises(ConfigError, match="/demlink/dev/telegram_token"):
        SsmSecretProvider(client, "dev").get("telegram_token")


def test_agent_is_started_without_waiting(aws) -> None:
    client, stub = aws("lambda")
    stub.add_response(
        "invoke",
        {"StatusCode": 202},
        {
            "FunctionName": "arn:agent",
            "InvocationType": "Event",
            "Payload": JOB.model_dump_json().encode(),
        },
    )
    LambdaAgentTrigger(client, "arn:agent").trigger(JOB)
    stub.assert_no_pending_responses()


def test_learning_job_is_started_without_waiting(aws) -> None:
    client, stub = aws("lambda")
    stub.add_response(
        "invoke",
        {"StatusCode": 202},
        {"FunctionName": "learn", "InvocationType": "Event", "Payload": b"{}"},
    )
    LambdaLearningTrigger(client, "learn").start()
    stub.assert_no_pending_responses()
    with pytest.raises(ConfigError):
        LambdaLearningTrigger(client, None).start()


# The settings that template.yaml gives to the learning function. The other
# functions also read the Telegram token when they start.
CLOUD = {
    "STAGE": "dev",
    "STORE": "dynamodb",
    "SCHEDULER": "eventbridge",
    "AGENT_TRIGGER": "lambda",
    "MODEL_STORE": "s3",
    "AUTH_MODE": "cognito",
    "SECRETS_PROVIDER": "ssm",
    "AWS_REGION": "eu-west-1",
    "MODEL_BUCKET": "models",
    "USER_POOL_ID": "eu-west-1_x",
    "USER_POOL_CLIENT_ID": "client",
    "AGENT_FUNCTION_ARN": "arn:agent",
    "SCHEDULER_ROLE_ARN": "arn:role",
    "LEARNING_FUNCTION_NAME": "learn",
}


def test_cloud_settings_build_every_aws_adapter(aws) -> None:
    deps = build_deps(load_settings(CLOUD))
    adapters = (
        deps.repos.donors,
        deps.scheduler,
        deps.agent_trigger,
        deps.learning_trigger,
        deps.model_store,
        deps.secrets,
        deps.authenticator,
    )
    assert all(type(adapter).__module__.startswith("app.adapters.aws") for adapter in adapters)


@pytest.mark.parametrize(
    "change",
    [
        {"MODEL_BUCKET": ""},
        {"USER_POOL_ID": ""},
        {"AGENT_FUNCTION_ARN": ""},
        {"SCHEDULER_ROLE_ARN": ""},
        {"AGENT_TRIGGER": "local"},
    ],
)
def test_incomplete_cloud_settings_stop_the_start(aws, change) -> None:
    with pytest.raises(ConfigError):
        build_deps(load_settings({**CLOUD, **change}))
