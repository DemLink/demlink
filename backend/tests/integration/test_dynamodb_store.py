"""The shared repository suite against real DynamoDB behaviour (S17).

Runs against AWS, or against DynamoDB Local when AWS_ENDPOINT_URL_DYNAMODB is
set. Tables come from ``template.yaml``, get a random prefix, and are deleted
at the end:

    pytest -m aws tests/integration/test_dynamodb_store.py
"""

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import boto3
import pytest
import yaml

from app.adapters.aws.dynamodb_store import build_dynamodb_repositories
from app.adapters.local.clocks import FakeClock
from app.config import load_settings
from app.domain.enums import AgentStep
from app.domain.errors import ConfigError, VersionConflict
from app.domain.models import AgentDecision, Donor
from tests.integration.repository_suite import _make_request, run_repository_suite

pytestmark = pytest.mark.aws

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)
REGION = os.environ.get("AWS_REGION", "eu-west-1")
TEMPLATE = Path(__file__).resolve().parents[3] / "template.yaml"


class _TemplateLoader(yaml.SafeLoader):
    """Reads CloudFormation tags such as ``!Sub`` as plain values."""


def _plain(loader, _suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return node.value
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_mapping(node, deep=True)


_TemplateLoader.add_multi_constructor("!", _plain)


def _table_definitions(prefix: str) -> list[dict]:
    template = yaml.load(TEMPLATE.read_text(encoding="utf-8"), Loader=_TemplateLoader)
    tables = [
        resource["Properties"]
        for resource in template["Resources"].values()
        if resource["Type"] == "AWS::DynamoDB::Table"
    ]
    return [
        {
            **{name: table[name] for name in ("AttributeDefinitions", "KeySchema")},
            "TableName": table["TableName"].replace("demlink-${Stage}-", prefix),
            "ProvisionedThroughput": {"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
        }
        for table in tables
    ]


@pytest.fixture
def make_repos():
    """Factory for repositories on new, empty tables."""
    client = boto3.client("dynamodb", region_name=REGION)
    created: list[str] = []

    def make():
        prefix = f"demlink-test-{uuid.uuid4().hex[:8]}-"
        definitions = _table_definitions(prefix)
        assert len(definitions) == 9
        for definition in definitions:
            client.create_table(**definition)
            created.append(definition["TableName"])
        for definition in definitions:
            client.get_waiter("table_exists").wait(
                TableName=definition["TableName"], WaiterConfig={"Delay": 2}
            )
        settings = load_settings({"AWS_REGION": REGION, "TABLE_PREFIX": prefix})
        return build_dynamodb_repositories(settings, FakeClock(NOW))

    yield make
    for name in created:
        client.delete_table(TableName=name)


def test_dynamodb_passes_shared_repository_suite(make_repos) -> None:
    run_repository_suite(make_repos)


def test_details_of_dynamodb(make_repos) -> None:
    repos = make_repos()

    # More than 1 MB needs several pages.
    for number in range(30):
        name = "x" * 50_000
        repos.donors.put(Donor(donor_id=f"tg-{number}", telegram_chat_id=number, full_name=name))
    assert len(repos.donors.list_all()) == 30

    # Two decisions at the same moment are both kept, in order.
    for action in ("first", "second"):
        repos.decisions.add(
            AgentDecision(
                request_id="r-1",
                decided_at=NOW,
                step=AgentStep.CHECK,
                action=action,
                facts={"share": 0.1, "count": 3},
                reason="test",
                explanation="test",
            )
        )
    decisions = repos.decisions.for_request("r-1")
    assert [d.action for d in decisions] == ["first", "second"]
    assert decisions[0].facts == {"share": 0.1, "count": 3}

    repos.requests.create(_make_request("r-1"))
    with pytest.raises(VersionConflict):
        repos.requests.create(_make_request("r-1"))


def test_missing_table_has_a_clear_message() -> None:
    settings = load_settings({"AWS_REGION": REGION, "TABLE_PREFIX": "demlink-none-"})
    with pytest.raises(ConfigError, match="demlink-none-donors"):
        build_dynamodb_repositories(settings, FakeClock(NOW)).donors.get("tg-1")
