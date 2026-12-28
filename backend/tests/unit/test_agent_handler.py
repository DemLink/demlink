"""Lambda entry point of the agent: both callers send the same event."""

import json

import pytest
from pydantic import ValidationError

from app.agent import run
from app.domain.models import WakeUp

JOB = WakeUp(request_id="r-1", step="check", token="r-1:check:1")


@pytest.fixture
def started(monkeypatch, deps) -> list[WakeUp]:
    jobs: list[WakeUp] = []
    monkeypatch.setattr(run, "get_deps", lambda: deps)
    monkeypatch.setattr(run, "wake_up", lambda job, _deps: jobs.append(job))
    return jobs


def test_event_of_the_trigger_and_of_the_scheduler(started) -> None:
    from_trigger = json.loads(JOB.model_dump_json().encode())  # Lambda decodes the payload
    from_scheduler = {"request_id": "r-1", "step": "check", "token": "r-1:check:1"}
    assert run.handler(from_trigger, None) == {"ok": True}
    assert run.handler(from_scheduler, None) == {"ok": True}
    assert started == [JOB, JOB]


@pytest.mark.parametrize("event", [{}, {"request_id": "r-1", "step": "dance", "token": "x"}])
def test_unknown_event_is_refused(started, event) -> None:
    with pytest.raises(ValidationError):
        run.handler(event, None)
    assert started == []


def test_unknown_request_does_not_fail(monkeypatch, deps) -> None:
    monkeypatch.setattr(run, "get_deps", lambda: deps)
    assert run.handler(JOB.model_dump(), None) == {"ok": True}
