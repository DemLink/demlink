"""Creates boto3 clients. Credentials always come from the AWS default chain."""

import boto3
from botocore.config import Config

from app.config import Settings


def client(service: str, settings: Settings, **config: object):
    """A client in the configured Region. ``config`` sets timeouts and retries."""
    return boto3.client(service, region_name=settings.aws_region, config=Config(**config))


def resource(service: str, settings: Settings, **config: object):
    return boto3.resource(service, region_name=settings.aws_region, config=Config(**config))
