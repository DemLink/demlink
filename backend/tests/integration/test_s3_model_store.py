"""The model store tests against S3 (S17).

Needs an existing bucket: ``TEST_MODEL_BUCKET=<name> pytest -m aws ...``.
Objects are written under a random kind and deleted afterwards.
"""

import os
import uuid

import boto3
import pytest

from app.adapters.aws.s3_model_store import S3ModelStore
from app.domain.errors import NotFound

pytestmark = pytest.mark.aws


@pytest.fixture
def kind() -> str:
    return f"test-{uuid.uuid4().hex[:8]}"


@pytest.fixture
def store(clock, kind):
    bucket = os.environ.get("TEST_MODEL_BUCKET")
    if not bucket:
        pytest.skip("set TEST_MODEL_BUCKET to run this test")
    client = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "eu-west-1"))
    yield S3ModelStore(client, bucket, clock)
    listed = client.list_objects_v2(Bucket=bucket, Prefix=f"models/{kind}/")
    for entry in listed.get("Contents", []):
        client.delete_object(Bucket=bucket, Key=entry["Key"])


def test_versions_and_rollback(store, clock, kind) -> None:
    assert store.load(kind) is None
    assert store.history(kind) == []
    first = store.save(kind, {"bias": 1, "metrics": {"test_auc": 0.6}})
    second = store.save(kind, {"bias": 2, "metrics": {"test_auc": 0.7}})  # same second
    clock.advance(minutes=5)
    rejected = store.save(kind, {"bias": 3, "metrics": {"promoted": False}}, make_current=False)
    assert store.load(kind)["bias"] == 2
    assert [entry["version"] for entry in store.history(kind)] == [first, second, rejected]
    assert store.rollback(kind) == first
    assert store.load(kind)["bias"] == 1
    with pytest.raises(NotFound):
        store.rollback(kind)
