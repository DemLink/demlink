"""Webhook endpoint: secret check and always-200 behaviour."""

import pytest
from fastapi.testclient import TestClient

from app.bot.webhook import SECRET_HEADER, app, get_deps


class _Secrets:
    def get(self, name: str) -> str:
        assert name == "telegram_secret"
        return "right"


@pytest.fixture
def client(deps):
    deps.secrets = _Secrets()
    app.dependency_overrides[get_deps] = lambda: deps
    yield TestClient(app)
    app.dependency_overrides.clear()


UPDATE = {"update_id": 1, "message": {"chat": {"id": 9, "type": "private"}, "text": "/start"}}


@pytest.mark.parametrize("headers", [{}, {SECRET_HEADER: "wrong"}])
def test_wrong_secret_is_refused(client, messenger, headers) -> None:
    assert client.post("/", json=UPDATE, headers=headers).status_code == 403
    assert messenger.sent == []


def test_right_secret_handles_the_update(client, messenger) -> None:
    response = client.post("/", json=UPDATE, headers={SECRET_HEADER: "right"})
    assert (response.status_code, response.json()) == (200, {"ok": True})
    assert len(messenger.to(9)) == 1


@pytest.mark.parametrize("body", [b"not json", b"[]", b'{"update_id": 2, "message": 5}'])
def test_errors_are_still_answered_with_200(client, body) -> None:
    response = client.post("/", content=body, headers={SECRET_HEADER: "right"})
    assert response.status_code == 200
