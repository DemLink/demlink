"""Shared DynamoDB access: conversion, conditional writes and paging.

Every read is strongly consistent. The agent reads its own writes within one
wake-up, and an old copy could lead to a wrong decision.
"""

from decimal import Decimal
from typing import TypeVar

from boto3.dynamodb.conditions import Attr, ConditionBase
from botocore.exceptions import ClientError
from pydantic import BaseModel

from app.domain.errors import ConfigError

T = TypeVar("T", bound=BaseModel)


def to_item(model: BaseModel, **extra: object) -> dict:
    """Turn a model into a DynamoDB item. ``extra`` adds attributes, such as keys."""
    return _encode({**model.model_dump(mode="json"), **extra})


def _encode(value: object) -> object:
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: _encode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_encode(item) for item in value]
    return value


def _decode(value: object) -> object:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {key: _decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_decode(item) for item in value]
    return value


class DynamoTable:
    """One table. Missing tables and lost conditions get clear results."""

    def __init__(self, resource: object, name: str) -> None:
        self.name = name
        self._table = resource.Table(name)

    def get(self, model_cls: type[T], key: dict) -> T | None:
        item = self._call("get_item", Key=key, ConsistentRead=True).get("Item")
        return self._load(model_cls, item) if item else None

    def put(self, item: dict, condition: ConditionBase | None = None) -> bool:
        """Write an item. Returns False when ``condition`` does not hold."""
        extra = {"ConditionExpression": condition} if condition else {}
        try:
            self._call("put_item", Item=item, **extra)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def put_new(self, item: dict, key: str) -> bool:
        """Write an item only if none with this key exists."""
        return self.put(item, Attr(key).not_exists())

    def delete(self, key: dict) -> None:
        self._call("delete_item", Key=key)

    def query(self, model_cls: type[T], key_condition: ConditionBase) -> list[T]:
        """All items under one partition key, in the order of the sort key."""
        return self._read_pages(model_cls, "query", KeyConditionExpression=key_condition)

    def scan(self, model_cls: type[T], condition: ConditionBase | None = None) -> list[T]:
        """Read the whole table and keep the items that match. The order is not defined."""
        extra = {"FilterExpression": condition} if condition else {}
        return self._read_pages(model_cls, "scan", **extra)

    def _read_pages(self, model_cls: type[T], action: str, **params: object) -> list[T]:
        found: list[T] = []
        while True:
            page = self._call(action, ConsistentRead=True, **params)
            found += [self._load(model_cls, item) for item in page["Items"]]
            if "LastEvaluatedKey" not in page:
                return found
            params["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def _call(self, action: str, **params: object) -> dict:
        try:
            return getattr(self._table, action)(**params)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ResourceNotFoundException":
                raise ConfigError(
                    f"DynamoDB table {self.name} does not exist. Check TABLE_PREFIX, "
                    "AWS_REGION, and that the stack is deployed."
                ) from None
            raise

    def _load(self, model_cls: type[T], item: dict) -> T:
        try:
            return model_cls.model_validate(_decode(item))
        except ValueError:
            # The original message is dropped because it can repeat personal data.
            raise ValueError(f"Invalid item in {self.name}") from None
