"""Telegram client and polling runner with a stubbed HTTP session."""

import logging

import pytest
import requests

from app.adapters.telegram.client import TelegramClient, TelegramError, TelegramMessenger
from app.adapters.telegram.polling import PollingRunner
from app.domain.errors import ConfigError
from app.domain.models import Button

TOKEN = "123:do-not-print"


class StubSession:
    """Returns prepared answers and records the calls."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, dict]] = []

    def post(self, url, json, timeout):
        self.calls.append((url.rsplit("/", 1)[1], json))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        response = requests.Response()
        response.status_code = status
        response.json = lambda: body
        return response


def _ok(result=None):
    return (200, {"ok": True, "result": result})


def test_send_text_with_buttons() -> None:
    session = StubSession(_ok())
    result = TelegramMessenger(TOKEN, session).send_text(
        5, "hi", [[Button(label="Yes", data="ans:yes:r-1")]]
    )
    assert result.ok
    assert session.calls == [
        (
            "sendMessage",
            {
                "chat_id": 5,
                "text": "hi",
                "reply_markup": {
                    "inline_keyboard": [[{"text": "Yes", "callback_data": "ans:yes:r-1"}]]
                },
            },
        )
    ]


def test_blocked_and_failed_sends() -> None:
    blocked = (403, {"ok": False, "description": "Forbidden: bot was blocked by the user"})
    failed = (500, {"ok": False, "description": "Internal"})
    messenger = TelegramMessenger(TOKEN, StubSession(blocked, failed))
    assert messenger.send_text(5, "hi").blocked is True
    result = messenger.request_contact(5, "phone?")
    assert (result.ok, result.blocked) == (False, False)


def test_token_never_reaches_logs_or_errors(caplog) -> None:
    error = requests.ConnectionError(f"https://api.telegram.org/bot{TOKEN}/sendMessage")
    messenger = TelegramMessenger(TOKEN, StubSession(error, error))
    with caplog.at_level(logging.DEBUG):
        result = messenger.send_text(5, "hi")
        messenger.answer_callback("1")
    assert not result.ok
    assert TOKEN not in caplog.text + str(result.error)


def _runner(deps, tmp_path, *answers):
    session = StubSession(*answers)
    return PollingRunner(TelegramClient(TOKEN, session), deps, tmp_path / "offset.txt"), session


def test_polling_handles_updates_and_remembers_the_offset(deps, messenger, tmp_path) -> None:
    updates = [
        {"update_id": 7, "message": {"chat": None}},  # damaged, must not stop the batch
        {"update_id": 8, "message": {"chat": {"id": 3, "type": "private"}, "text": "/start"}},
    ]
    runner, session = _runner(deps, tmp_path, _ok(updates), _ok([]))
    assert runner.poll_once(timeout=0) == 2
    assert len(messenger.to(3)) == 1
    runner.poll_once(timeout=0)
    assert session.calls[1][1]["offset"] == 9


def test_polling_refuses_a_bot_with_webhook(deps, tmp_path) -> None:
    webhook = _ok({"url": "https://example.com"})
    runner, _ = _runner(deps, tmp_path, webhook)
    with pytest.raises(ConfigError):
        runner.prepare(delete_webhook=False)
    runner, session = _runner(deps, tmp_path, webhook, _ok(True))
    runner.prepare(delete_webhook=True)
    assert session.calls[-1][0] == "deleteWebhook"


def test_client_reports_api_errors() -> None:
    client = TelegramClient(TOKEN, StubSession((401, {"ok": False, "description": "Unauthorized"})))
    with pytest.raises(TelegramError) as error:
        client.call("getMe", {})
    assert error.value.status == 401
