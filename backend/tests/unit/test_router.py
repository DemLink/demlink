"""Update routing and de-duplication."""

import logging

from app.bot.router import handle_update
from app.bot.templates import t


def test_repeated_update_has_one_effect(deps, donor_chat, messenger) -> None:
    update = donor_chat(1001).text("/start")
    sent = len(messenger.sent)
    handle_update(update, deps)
    assert len(messenger.sent) == sent


def test_unknown_button_is_answered_and_ignored(deps, donor_chat, messenger) -> None:
    donor_chat(1001).tap("xyz:1")
    assert messenger.answered_callbacks == ["cb-xyz:1"]
    assert messenger.sent == []


def test_unknown_chat_is_asked_to_register(donor_chat, messenger) -> None:
    donor_chat(1001).text("hello")
    donor_chat(1002).tap("reg:agree")
    donor_chat(1003).text("stop")
    for chat_id in (1001, 1002, 1003):
        assert messenger.last_text(chat_id) == t("not_registered")


def test_other_updates_are_ignored(deps, messenger) -> None:
    group = {"id": -5, "type": "group"}
    for number, update in enumerate(
        [
            {"edited_message": {"chat": {"id": 1}, "text": "/start"}},
            {"message": {"chat": group, "text": "/start"}},
            {"callback_query": {"id": "1", "data": "reg:agree"}},
            {"message": {}},
        ]
    ):
        handle_update({"update_id": number, **update}, deps)
    handle_update({"message": {"chat": {"id": 1}, "text": "/start"}}, deps)  # no update_id
    assert messenger.sent == []


def test_photo_during_registration_repeats_the_question(deps, donor_chat, messenger) -> None:
    donor = donor_chat(1001)
    donor.text("/start")
    handle_update(
        {"update_id": 900, "message": {"chat": {"id": 1001, "type": "private"}, "photo": []}}, deps
    )
    assert messenger.last_text(1001) == t("consent")


def test_writing_again_makes_a_donor_reachable(deps, donor_chat) -> None:
    donor_chat(1001).register()
    donor = deps.repos.donors.get_by_chat(1001)
    deps.repos.donors.put(donor.model_copy(update={"reachable": False}))
    donor_chat(1001).text("hello")
    assert deps.repos.donors.get_by_chat(1001).reachable is True


def test_logs_contain_no_name_or_phone(donor_chat, caplog) -> None:
    with caplog.at_level(logging.DEBUG):
        donor_chat(1001).register(name="Very Private", phone="+251911999888")
    assert caplog.text
    assert "Private" not in caplog.text
    assert "911999888" not in caplog.text
