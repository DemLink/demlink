"""DynamoDB access with a stubbed client. The real behaviour is tested by
``tests/integration/test_dynamodb_store.py``."""

from decimal import Decimal

import boto3
import pytest
from boto3.dynamodb.conditions import Attr
from botocore.stub import ANY, Stubber

from app.adapters.aws.dynamodb_table import DynamoTable, to_item
from app.domain.errors import ConfigError
from app.domain.models import Donor

DONOR = Donor(donor_id="tg-1", telegram_chat_id=1, opted_in=True)


@pytest.fixture
def stub(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    resource = boto3.resource("dynamodb", region_name="eu-west-1")
    stubber = Stubber(resource.meta.client)
    stubber.activate()
    stubber.table = DynamoTable(resource, "demlink-dev-donors")
    return stubber


def wire_item(number: int) -> dict:
    return {
        "donor_id": {"S": f"tg-{number}"},
        "telegram_chat_id": {"N": str(number)},
        "opted_in": {"BOOL": True},
    }


def test_floats_become_decimals_at_every_level() -> None:
    from app.domain.models import DemandForecast

    forecast = DemandForecast(
        blood_type="O-", week="2027-W02", centre_id="c", predicted_units=0.1, model_version="m"
    )
    item = to_item(forecast, extra={"scores": [0.25, 1], "name": "x"})
    assert item["predicted_units"] == Decimal("0.1")
    assert item["extra"] == {"scores": [Decimal("0.25"), 1], "name": "x"}


def test_scan_reads_every_page_consistently(stub) -> None:
    key = {"donor_id": {"S": "tg-1"}}
    first = {"Items": [wire_item(1)], "LastEvaluatedKey": key}
    common = {"TableName": "demlink-dev-donors", "ConsistentRead": True}
    stub.add_response("scan", first, common)
    stub.add_response(
        "scan", {"Items": [wire_item(2)]}, {**common, "ExclusiveStartKey": {"donor_id": "tg-1"}}
    )
    assert [d.donor_id for d in stub.table.scan(Donor)] == ["tg-1", "tg-2"]
    stub.assert_no_pending_responses()


def test_condition_that_does_not_hold(stub) -> None:
    stub.add_client_error("put_item", "ConditionalCheckFailedException")
    assert stub.table.put(to_item(DONOR), Attr("version").eq(1)) is False


def test_missing_table_is_named(stub) -> None:
    stub.add_client_error("get_item", "ResourceNotFoundException")
    with pytest.raises(ConfigError, match="demlink-dev-donors"):
        stub.table.get(Donor, {"donor_id": "tg-1"})


def test_bad_item_is_reported_without_its_content(stub) -> None:
    item = {**wire_item(1), "full_name": {"S": "Private Name"}, "opted_in": {"S": "maybe"}}
    stub.add_response(
        "get_item", {"Item": item}, {"TableName": ANY, "Key": ANY, "ConsistentRead": True}
    )
    with pytest.raises(ValueError, match="demlink-dev-donors") as error:
        stub.table.get(Donor, {"donor_id": "tg-1"})
    assert "Private Name" not in str(error.value)
