"""Checks that a deployed agent wakes up (S19).

    API_URL=... ID_TOKEN=... pytest -m aws tests/external/test_aws_agent_flow.py

Creates one urgent request, waits for the proposed wave and cancels the
request. Without approval no donor gets a message.
"""

import os
import time
from datetime import datetime, timedelta, timezone

import pytest
import requests

pytestmark = pytest.mark.aws


def test_agent_proposes_a_wave() -> None:
    url, token = os.environ.get("API_URL", "").rstrip("/"), os.environ.get("ID_TOKEN")
    if not url or not token:
        pytest.skip("set API_URL and ID_TOKEN (bank_staff) to run this test")
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {token}"

    created = session.post(
        f"{url}/requests",
        json={
            "blood_type": "O+",
            "units_needed": 1,
            "deadline": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
            "centre_id": "bole_centre",
            "urgency": "urgent",
        },
        timeout=30,
    )
    assert created.status_code == 201, created.text
    request_url = f"{url}/requests/{created.json()['request_id']}"
    try:
        actions: list[str] = []
        for _ in range(12):
            time.sleep(5)
            progress = session.get(f"{request_url}/progress", timeout=30).json()
            actions = [decision["action"] for decision in progress["decisions"]]
            if actions:
                break
        assert actions, "the agent did nothing within a minute"
    finally:
        cancelled = session.post(f"{request_url}/cancel", json={"reason": "test"}, timeout=30)
    assert cancelled.status_code == 200
