"""Model store in the S3 model bucket, with the same layout as the local one."""

import json
import logging

from app.adapters.versioned_models import VersionedModelStore
from app.config import Settings
from app.domain.errors import ConfigError
from app.ports.clock import Clock
from app.ports.model_store import ModelKind

logger = logging.getLogger(__name__)


class S3ModelStore(VersionedModelStore):
    """Objects are named ``models/<kind>/<version>.json``."""

    def __init__(self, client: object, bucket: str, clock: Clock) -> None:
        super().__init__(clock)
        self._client = client
        self._bucket = bucket

    @classmethod
    def from_settings(cls, settings: Settings, clock: Clock) -> "S3ModelStore":
        from app.adapters.aws.clients import client

        if not settings.model_bucket:
            raise ConfigError("MODEL_STORE=s3 needs MODEL_BUCKET")
        return cls(client("s3", settings), settings.model_bucket, clock)

    def _read(self, kind: ModelKind, name: str) -> dict | None:
        try:
            answer = self._client.get_object(Bucket=self._bucket, Key=f"models/{kind}/{name}.json")
        except self._client.exceptions.NoSuchKey:
            return None
        try:
            data = json.loads(answer["Body"].read())
        except ValueError:
            logger.warning("Model %s cannot be read and is ignored", name)
            return None
        return data if isinstance(data, dict) else None

    def _write(self, kind: ModelKind, name: str, data: dict) -> None:
        self._client.put_object(
            Bucket=self._bucket,
            Key=f"models/{kind}/{name}.json",
            Body=json.dumps(data, indent=2).encode(),
            ContentType="application/json",
        )

    def _names(self, kind: ModelKind) -> set[str]:
        prefix = f"models/{kind}/"
        pages = self._client.get_paginator("list_objects_v2").paginate(
            Bucket=self._bucket, Prefix=prefix
        )
        keys = [entry["Key"] for page in pages for entry in page.get("Contents", [])]
        return {key[len(prefix) :].removesuffix(".json") for key in keys if key.endswith(".json")}
