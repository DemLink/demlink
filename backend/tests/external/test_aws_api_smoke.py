"""Quick checks of a deployed stage (S18). They change nothing.

API_URL=... WEBHOOK_URL=... pytest -m aws tests/external/test_aws_api_smoke.py
ID_TOKEN=...   # optional: ID token of a signed-in staff member
"""

import os

import pytest
import requests

pytestmark = pytest.mark.aws


def _setting(name: str) -> str:
    value = os.environ.get(name, "").rstrip("/")
    if not value:
        pytest.skip(f"set {name} to run this test")
    return value


def test_health_is_public() -> None:
    assert requests.get(f"{_setting('API_URL')}/health", timeout=30).status_code == 200


def test_requests_need_a_valid_token() -> None:
    url = f"{_setting('API_URL')}/requests"
    assert requests.get(url, timeout=30).status_code == 401
    # The development header must mean nothing on AWS.
    fake = {"X-Dev-User": "eve:bank_staff"}
    assert requests.get(url, headers=fake, timeout=30).status_code == 401
    assert requests.get(url, headers={"Authorization": "Bearer x"}, timeout=30).status_code == 401


def test_signed_in_user() -> None:
    headers = {"Authorization": f"Bearer {_setting('ID_TOKEN')}"}
    answer = requests.get(f"{_setting('API_URL')}/me", headers=headers, timeout=30)
    assert answer.status_code == 200
    assert answer.json()["groups"]


def test_webhook_refuses_calls_without_the_secret() -> None:
    answer = requests.post(_setting("WEBHOOK_URL"), json={"update_id": 1}, timeout=30)
    assert answer.status_code == 403
