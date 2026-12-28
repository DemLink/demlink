"""Routes Telegram updates to services (docs/03-data-flows.md section 5).

The same function serves the webhook, the polling runner and the fake donor.
"""

import logging

from app.bot.templates import t
from app.deps import Deps
from app.services import registration, responses

logger = logging.getLogger(__name__)

_RESPONSE_PREFIXES = ("ans:", "slot:", "rc:")


def handle_update(update: dict, deps: Deps) -> None:
    """Process one update once. A repeated ``update_id`` is ignored.

    The update is marked before it is handled. If handling crashes, the update
    is lost, but the donor never gets the same effect twice.
    """
    update_id = update.get("update_id")
    if not isinstance(update_id, int):
        logger.warning("Update without update_id ignored")
        return
    if not deps.repos.processed_updates.mark_if_new(update_id):
        logger.info("Repeated update ignored update_id=%s", update_id)
        return
    if "callback_query" in update:
        _handle_button(update["callback_query"], deps)
    elif "message" in update:
        _handle_message(update["message"], deps)


def _handle_button(query: dict, deps: Deps) -> None:
    deps.messenger.answer_callback(str(query.get("id", "")))
    chat = (query.get("message") or {}).get("chat") or {}
    if not _is_private(chat):
        return
    chat_id = chat["id"]
    _mark_reachable(chat_id, deps)
    data = query.get("data") or ""
    if data.startswith("reg:"):
        registration.handle(chat_id, deps, button=data.removeprefix("reg:"))
    elif data.startswith(_RESPONSE_PREFIXES):
        responses.handle_button(chat_id, data, deps)
    else:
        logger.warning("Unknown button ignored donor_id=tg-%s", chat_id)


def _handle_message(message: dict, deps: Deps) -> None:
    chat = message.get("chat") or {}
    if not _is_private(chat):
        return
    chat_id = chat["id"]
    _mark_reachable(chat_id, deps)
    text = message.get("text")
    command = (text or "").strip().lower().removeprefix("/")

    if command == "stop":
        registration.opt_out(chat_id, deps)
    elif command == "start":
        registration.start(chat_id, deps)
    elif registration.is_registering(chat_id, deps):
        contact = message.get("contact") or {}
        registration.handle(
            chat_id,
            deps,
            text=text,
            phone=contact.get("phone_number"),
            contact_user_id=contact.get("user_id"),
            from_user_id=(message.get("from") or {}).get("id"),
        )
    elif deps.repos.donors.get_by_chat(chat_id) is None:
        deps.messenger.send_text(chat_id, t("not_registered"))
    elif text:
        responses.handle_typed(chat_id, text, deps)


def _is_private(chat: dict) -> bool:
    """The bot only talks to people, never to groups or channels."""
    return isinstance(chat.get("id"), int) and chat.get("type", "private") == "private"


def _mark_reachable(chat_id: int, deps: Deps) -> None:
    """A donor who writes again after blocking the bot can receive messages again."""
    donor = deps.repos.donors.get_by_chat(chat_id)
    if donor is not None and not donor.reachable:
        deps.repos.donors.put(donor.model_copy(update={"reachable": True}))
