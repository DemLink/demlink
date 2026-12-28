"""Manual test with a real dev bot. Run: pytest -m external tests/external -q

Needs TELEGRAM_BOT_TOKEN in backend/.env and TELEGRAM_TEST_CHAT_ID in the environment.
"""

import os

import pytest

from app.adapters.telegram.client import TelegramMessenger
from app.config import load_settings

pytestmark = pytest.mark.external


def test_send_one_message() -> None:
    token = load_settings().telegram_bot_token
    chat_id = os.environ.get("TELEGRAM_TEST_CHAT_ID")
    if not token or token == "replace-me" or not chat_id:
        pytest.skip("Set TELEGRAM_BOT_TOKEN and TELEGRAM_TEST_CHAT_ID")
    assert TelegramMessenger(token).send_text(int(chat_id), "DemLink test message").ok
