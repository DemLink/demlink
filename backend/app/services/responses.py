"""What happens when a donor answers a request (docs/03-data-flows.md section 5).

The donor is always found through the chat id. Button data only names the
request and is checked against stored records.
"""

import logging
import re
from collections.abc import Callable
from datetime import datetime, timedelta

from app.bot import keyboards
from app.bot.templates import t
from app.deps import Deps
from app.domain.enums import (
    ACTIVE_BOOKING_STATUSES,
    FINAL_BOOKING_STATUSES,
    TERMINAL_REQUEST_STATUSES,
    AnswerSource,
    ContactRole,
    Intent,
    RequestStatus,
)
from app.domain.errors import InvalidState, NotFound, ValidationFailed
from app.domain.models import BloodRequest, Booking, Contact, Donor, StaffUser
from app.localtime import local_date, to_local
from app.services import booking as bookings
from app.services.interpretation import InterpretationContext, interpret
from app.services.request_changes import load_request
from app.services.slots import open_slots
from app.services.wakeups import trigger_agent

logger = logging.getLogger(__name__)

_REQUEST_ID = r"(?P<request_id>r-[\w-]{1,40})"
_ANSWER = re.compile(rf"ans:(?P<value>yes|no):{_REQUEST_ID}")
_SLOT = re.compile(rf"slot:{_REQUEST_ID}:(?P<value>\d{{4}})")
_RECONFIRM = re.compile(rf"rc:(?P<value>yes|no):{_REQUEST_ID}")

_UNANSWERED = frozenset({Intent.NONE, Intent.LATER, Intent.UNCLEAR})


def handle_button(chat_id: int, data: str, deps: Deps) -> None:
    """Handle an ``ans:``, ``slot:`` or ``rc:`` button."""
    donor = deps.repos.donors.get_by_chat(chat_id)
    if donor is None:
        deps.messenger.send_text(chat_id, t("not_registered"))
        return
    for pattern, action in _BUTTON_ACTIONS.items():
        match = pattern.fullmatch(data)
        if match:
            _with_open_contact(donor, match["request_id"], match["value"], action, deps)
            return
    _say(donor, "bad_input", deps)


def _with_open_contact(
    donor: Donor,
    request_id: str,
    value: str,
    action: Callable[[Donor, BloodRequest, Contact, str, Deps], None],
    deps: Deps,
) -> None:
    """Run ``action`` if the donor was invited and the request still accepts answers."""
    contact = deps.repos.contacts.get(request_id, donor.donor_id)
    request = deps.repos.requests.get(request_id)
    if contact is None or request is None:
        _say(donor, "no_open_request", deps)
    elif _is_closed(request, deps) or _outcome_recorded(contact, deps):
        _say(donor, "request_closed", deps)
    else:
        action(donor, request, contact, value, deps)


def _answer_button(
    donor: Donor, request: BloodRequest, contact: Contact, value: str, deps: Deps
) -> None:
    answer = _accept_yes if value == "yes" else _accept_no
    answer(donor, request, contact, AnswerSource.BUTTON, deps)


def _slot_button(
    donor: Donor, request: BloodRequest, contact: Contact, value: str, deps: Deps
) -> None:
    """Save the chosen time. The agent gives roles later."""
    if contact.intent != Intent.YES:
        _say(donor, "bad_input", deps)
        return
    slots = {f"{to_local(slot):%H%M}": slot for slot in _open_slots(request, deps)}
    slot = slots.get(value)
    if slot is None:
        _say(donor, "bad_input", deps)
        _ask_slot(donor, request, deps)
        return

    changed = slot != contact.chosen_slot
    is_standby = contact.role == ContactRole.STANDBY
    if contact.role == ContactRole.NONE and request.status == RequestStatus.BOOKED:
        is_standby = True  # Said yes in time, but chose a slot after the target was reached.
    role = ContactRole.STANDBY if is_standby else contact.role
    contact = contact.model_copy(update={"chosen_slot": slot, "role": role})
    if changed:
        deps.repos.contacts.put(contact)
    booking = _booking(contact, deps)
    if changed and booking and booking.status in ACTIVE_BOOKING_STATUSES:
        bookings.move_booking(booking, slot, deps)

    if is_standby:
        _say(donor, "standby_notice", deps)
        return
    _say_with_slot(donor, "slot_confirmed", request, slot, deps)
    if changed and contact.role == ContactRole.NONE:
        trigger_agent(request.request_id, "check", deps)


def _reconfirm_button(
    donor: Donor, request: BloodRequest, contact: Contact, value: str, deps: Deps
) -> None:
    booking = _booking(contact, deps)
    if booking is None or booking.status not in ACTIVE_BOOKING_STATUSES:
        _say(donor, "no_open_request", deps)
    elif value == "yes":
        bookings.confirm_again(booking, deps)
        _say_with_slot(donor, "reconfirmed", request, booking.slot_time, deps)
    else:
        _accept_no(donor, request, contact, AnswerSource.BUTTON, deps)


_BUTTON_ACTIONS = {_ANSWER: _answer_button, _SLOT: _slot_button, _RECONFIRM: _reconfirm_button}


def _accept_yes(
    donor: Donor,
    request: BloodRequest,
    contact: Contact,
    source: AnswerSource,
    deps: Deps,
    **changes: object,
) -> None:
    """Save a yes. The donor still has to choose a time before anything is booked."""
    if contact.intent == Intent.YES:
        _repeat_yes(donor, request, contact, deps)
        return
    # The confirmation target is already reached, so this donor waits (DI-06).
    too_late = request.status == RequestStatus.BOOKED
    role = ContactRole.STANDBY if too_late else ContactRole.NONE
    _save_answer(contact, Intent.YES, source, deps, role=role, chosen_slot=None, **changes)
    if too_late:
        _say(donor, "standby_notice", deps)
    else:
        _ask_slot(donor, request, deps)


def _repeat_yes(donor: Donor, request: BloodRequest, contact: Contact, deps: Deps) -> None:
    """The same answer again: change nothing, only show where the donor stands."""
    if contact.role == ContactRole.STANDBY:
        _say(donor, "standby_kept", deps)
    elif contact.chosen_slot:
        _say_with_slot(donor, "slot_confirmed", request, contact.chosen_slot, deps)
    else:
        _ask_slot(donor, request, deps)


def _accept_no(
    donor: Donor,
    request: BloodRequest,
    contact: Contact,
    source: AnswerSource,
    deps: Deps,
    **changes: object,
) -> None:
    """Save a no. A donor who had a booking frees the place for someone else."""
    booking = _booking(contact, deps)
    if contact.intent != Intent.NO:
        contact = _save_answer(
            contact, Intent.NO, source, deps, role=ContactRole.NONE, chosen_slot=None, **changes
        )
    if booking is None or booking.status not in ACTIVE_BOOKING_STATUSES:
        _say(donor, "no_thanks", deps)
        return
    promoted = bookings.cancel_booking(booking, deps)
    _say(donor, "booking_cancelled", deps)
    if promoted is None:
        trigger_agent(request.request_id, "promote", deps)


# --- Typed replies ---


def handle_typed(chat_id: int, text: str, deps: Deps) -> None:
    """Interpret a typed reply for the donor's newest unanswered request (DI-05)."""
    donor = deps.repos.donors.get_by_chat(chat_id)
    if donor is None:
        deps.messenger.send_text(chat_id, t("not_registered"))
        return
    open_contacts = [
        (contact, request)
        for contact in deps.repos.contacts.open_for_donor(donor.donor_id)
        if (request := deps.repos.requests.get(contact.request_id))
        and not _is_closed(request, deps)
    ]
    for contact, request in open_contacts:
        if contact.intent in _UNANSWERED:
            _interpret_reply(donor, request, contact, text, deps)
            return
    for contact, _ in open_contacts:
        if contact.intent == Intent.YES:
            # The donor already agreed, and now writes something else. This may be a
            # cancellation, so staff read it. Nothing changes until they decide.
            _save_answer(
                contact, Intent.YES, contact.answer_source, deps, text=text, needs_staff_review=True
            )
            _say(donor, "unclear_ack", deps)
            return
    logger.info("Typed reply without open request donor_id=%s", donor.donor_id)
    _say(donor, "no_open_request", deps)


def _interpret_reply(
    donor: Donor, request: BloodRequest, contact: Contact, text: str, deps: Deps
) -> None:
    result = interpret(
        text,
        InterpretationContext(
            request_blood_type=request.blood_type.value, request_date=local_date(request.deadline)
        ),
        deps.llm if _llm_allowed(donor, deps) else None,
        min_confidence=deps.recruitment.min_interpretation_confidence,
    )
    logger.info(
        "Reply interpreted request_id=%s donor_id=%s intent=%s source=%s",
        request.request_id,
        donor.donor_id,
        result.intent,
        result.source,
    )
    changes = {"text": text, "interpretation": result.model_dump(), "needs_staff_review": False}
    if result.time_note:
        changes["preferred_time_note"] = result.time_note

    source = AnswerSource.TYPED
    if result.intent == "yes":
        _accept_yes(donor, request, contact, source, deps, **changes)
    elif result.intent == "no":
        _accept_no(donor, request, contact, source, deps, **changes)
    elif result.intent == "later":
        _save_answer(contact, Intent.LATER, source, deps, **changes)
        _say(donor, "later_thanks", deps)
    else:
        changes["needs_staff_review"] = True
        _save_answer(contact, Intent.UNCLEAR, source, deps, **changes)
        _say(donor, "unclear_ack", deps)


def _llm_allowed(donor: Donor, deps: Deps) -> bool:
    """Limit language model calls per donor. Typed replies of the last hour are counted."""
    since = deps.clock.now() - timedelta(hours=1)
    recent = sum(
        1
        for contact in deps.repos.contacts.open_for_donor(donor.donor_id)
        for entry in contact.reply_history
        if entry.get("text") and datetime.fromisoformat(entry["at"]) > since
    )
    return recent < deps.config.llm_max_calls_per_hour


def resolve_unclear(
    request_id: str, donor_id: str, intent: str, user: StaffUser, deps: Deps
) -> Contact:
    """Staff read a typed reply and decide if it means yes or no."""
    if intent not in {"yes", "no"}:
        raise ValidationFailed("intent must be yes or no")
    request = load_request(deps.repos, request_id)
    contact = deps.repos.contacts.get(request_id, donor_id)
    donor = deps.repos.donors.get(donor_id)
    if contact is None or donor is None:
        raise NotFound(f"Donor {donor_id} was not contacted for request {request_id}")
    if not contact.needs_staff_review:
        raise InvalidState("This reply does not wait for a review")
    if _is_closed(request, deps):
        raise InvalidState("The request is closed")

    contact = contact.model_copy(update={"needs_staff_review": False})
    deps.repos.contacts.put(contact)
    answer = _accept_yes if intent == "yes" else _accept_no
    answer(donor, request, contact, AnswerSource.STAFF, deps, by=user.user_id)
    return deps.repos.contacts.get(request_id, donor_id)


# --- Helpers ---


def _save_answer(
    contact: Contact,
    intent: Intent,
    source: AnswerSource | None,
    deps: Deps,
    text: str | None = None,
    by: str | None = None,
    **changes: object,
) -> Contact:
    """Store an answer and add it to the reply history."""
    now = deps.clock.now()
    entry = {
        "at": now.isoformat(),
        "source": source.value if source else None,
        "intent": intent.value,
        "text": text,
    }
    if by:
        entry["by"] = by
    if text is not None:
        changes["reply_text"] = text
    if intent != contact.intent or contact.answered_at is None:
        changes["answered_at"] = now
    updated = contact.model_copy(
        update={
            "intent": intent,
            "answer_source": source,
            "reply_history": [*contact.reply_history, entry],
            **changes,
        }
    )
    deps.repos.contacts.put(updated)
    return updated


def _is_closed(request: BloodRequest, deps: Deps) -> bool:
    return request.status in TERMINAL_REQUEST_STATUSES or deps.clock.now() >= request.deadline


def _booking(contact: Contact, deps: Deps) -> Booking | None:
    return deps.repos.bookings.get(bookings.booking_id(contact.request_id, contact.donor_id))


def _outcome_recorded(contact: Contact, deps: Deps) -> bool:
    booking = _booking(contact, deps)
    return booking is not None and booking.status in FINAL_BOOKING_STATUSES


def _open_slots(request: BloodRequest, deps: Deps) -> list[datetime]:
    return open_slots(request, deps.centres[request.centre_id], deps.clock.now())


def _ask_slot(donor: Donor, request: BloodRequest, deps: Deps) -> None:
    slots = _open_slots(request, deps)
    if not slots:
        _say(donor, "no_slots_left", deps)
        return
    text = t("ask_slot", donor.language, date=f"{to_local(slots[0]):%a %d %b}")
    deps.messenger.send_text(
        donor.telegram_chat_id, text, keyboards.slots(request.request_id, slots)
    )


def _say_with_slot(
    donor: Donor, template: str, request: BloodRequest, slot: datetime, deps: Deps
) -> None:
    centre = deps.centres[request.centre_id].name
    text = t(template, donor.language, slot=bookings.slot_text(slot), centre=centre)
    deps.messenger.send_text(donor.telegram_chat_id, text)


def _say(donor: Donor, template: str, deps: Deps) -> None:
    deps.messenger.send_text(donor.telegram_chat_id, t(template, donor.language))
