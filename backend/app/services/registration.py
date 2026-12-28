"""Donor registration, opt-out and opt-in (docs/03-data-flows.md section 1).

The donor record remembers the current step, so a donor can stop half-way and
continue later. Each step has one function that reads the answer and one that
asks the question.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from app.bot import keyboards
from app.bot.templates import t
from app.deps import Deps
from app.domain.enums import (
    ACTIVE_BOOKING_STATUSES,
    BloodType,
    Gender,
    Language,
    LastDonationBand,
    RegistrationState,
    WeightBand,
)
from app.domain.models import Donor
from app.localtime import local_date
from app.rules import age_on
from app.services.booking import booking_id, slot_text

logger = logging.getLogger(__name__)

_STEPS = list(RegistrationState)
_NAME = re.compile(r"[^\W\d_](?:[^\W\d_]|[ '\u2019-]){1,79}")
_DATE = re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})")
# Wide limits for storing a birth date. The eligibility rules check the real age limits.
_STORED_AGE_RANGE = range(16, 101)


@dataclass(frozen=True)
class Answer:
    """One incoming answer. Only the part the donor used is set."""

    text: str | None = None
    button: str | None = None
    phone: str | None = None


class InvalidAnswer(ValueError):
    """The answer does not fit the current question. Holds the template to send."""

    def __init__(self, template: str = "bad_input") -> None:
        super().__init__(template)
        self.template = template


def start(chat_id: int, deps: Deps) -> None:
    """Handle /start: begin, continue, or opt in again."""
    donor = deps.repos.donors.get_by_chat(chat_id)
    if donor is None:
        now = deps.clock.now()
        donor = Donor(
            donor_id=f"tg-{chat_id}", telegram_chat_id=chat_id, created_at=now, updated_at=now
        )
        deps.repos.donors.put(donor)
        logger.info("Registration started donor_id=%s", donor.donor_id)
    if donor.registration_state != RegistrationState.DONE:
        _ask(donor, deps)
        return
    _save(donor, deps, opted_in=True)
    logger.info("Opted in again donor_id=%s", donor.donor_id)
    deps.messenger.send_text(chat_id, t("welcome_back", donor.language))


def opt_out(chat_id: int, deps: Deps) -> None:
    """Handle /stop. It works in every state and keeps the registration step."""
    donor = deps.repos.donors.get_by_chat(chat_id)
    if donor is None:
        deps.messenger.send_text(chat_id, t("not_registered"))
        return
    _save(donor, deps, opted_in=False)
    logger.info("Opted out donor_id=%s", donor.donor_id)
    deps.messenger.send_text(chat_id, _stop_text(donor, deps))


def _stop_text(donor: Donor, deps: Deps) -> str:
    """Confirm the opt-out, and remind a booked donor that the time still stands."""
    for contact in deps.repos.contacts.open_for_donor(donor.donor_id):
        booking = deps.repos.bookings.get(booking_id(contact.request_id, donor.donor_id))
        if booking and booking.status in ACTIVE_BOOKING_STATUSES:
            request = deps.repos.requests.get(contact.request_id)
            return t(
                "stopped_with_booking",
                donor.language,
                slot=slot_text(booking.slot_time),
                centre=deps.centres[request.centre_id].name,
            )
    return t("stopped", donor.language)


def is_registering(chat_id: int, deps: Deps) -> bool:
    donor = deps.repos.donors.get_by_chat(chat_id)
    return donor is not None and donor.registration_state != RegistrationState.DONE


def handle(
    chat_id: int,
    deps: Deps,
    text: str | None = None,
    button: str | None = None,
    phone: str | None = None,
    contact_user_id: int | None = None,
    from_user_id: int | None = None,
) -> None:
    """Apply one answer to the current step and ask the next question.

    ``button`` is the callback data without the ``reg:`` prefix.
    """
    donor = deps.repos.donors.get_by_chat(chat_id)
    if donor is None:
        deps.messenger.send_text(chat_id, t("not_registered"))
        return
    step = donor.registration_state
    if step == RegistrationState.DONE:
        return  # An old button. The registration is already complete.
    try:
        if phone is not None and contact_user_id != from_user_id:
            raise InvalidAnswer("bad_phone")
        answer = Answer(text=text, button=button, phone=phone)
        changes = _READERS[step](answer, deps)
    except InvalidAnswer as problem:
        deps.messenger.send_text(chat_id, t(problem.template, donor.language))
        _ask(donor, deps)
        return

    next_step = changes.pop("registration_state", None) or _STEPS[_STEPS.index(step) + 1]
    donor = _save(donor, deps, registration_state=next_step, **changes)
    logger.info("Registration step=%s done donor_id=%s", step.value, donor.donor_id)
    _ask(donor, deps)


def _save(donor: Donor, deps: Deps, **changes: object) -> Donor:
    updated = donor.model_copy(update={**changes, "updated_at": deps.clock.now()})
    deps.repos.donors.put(updated)
    return updated


# --- Reading answers. Each function returns the donor fields to change. ---


def _button_value(answer: Answer, prefix: str) -> str:
    kind, _, value = (answer.button or "").partition(":")
    if kind != prefix or not value:
        raise InvalidAnswer
    return value


def _enum_reader(prefix: str, field: str, enum: type) -> Callable[[Answer, Deps], dict]:
    """Reader for a step that is answered with one of the values of ``enum``."""

    def read(answer: Answer, deps: Deps) -> dict:
        try:
            return {field: enum(_button_value(answer, prefix))}
        except ValueError as exc:
            raise InvalidAnswer from exc

    return read


def _read_consent(answer: Answer, deps: Deps) -> dict:
    if answer.button != "agree":
        raise InvalidAnswer
    return {"consent_at": deps.clock.now()}


def _read_name(answer: Answer, deps: Deps) -> dict:
    name = " ".join((answer.text or "").split())
    if not _NAME.fullmatch(name):
        raise InvalidAnswer
    return {"full_name": name}


def _read_birth_date(answer: Answer, deps: Deps) -> dict:
    match = _DATE.fullmatch((answer.text or "").strip())
    if not match:
        raise InvalidAnswer
    day, month, year = map(int, match.groups())
    try:
        born = date(year, month, day)
    except ValueError as exc:
        raise InvalidAnswer from exc
    if age_on(born, local_date(deps.clock.now())) not in _STORED_AGE_RANGE:
        raise InvalidAnswer
    return {"date_of_birth": born}


def _read_last_donation(answer: Answer, deps: Deps) -> dict:
    band = _enum_reader("ld", "last_donation_band", LastDonationBand)(answer, deps)
    return {**band, "last_donation_band_at": deps.clock.now()}


def _read_area(answer: Answer, deps: Deps) -> dict:
    area_id = _button_value(answer, "area")
    if area_id not in deps.areas.areas:
        raise InvalidAnswer
    return {"area_id": area_id}


def _read_phone(answer: Answer, deps: Deps) -> dict:
    if answer.phone is None:
        raise InvalidAnswer("bad_phone")
    return {"phone": normalise_phone(answer.phone)}


def _read_review(answer: Answer, deps: Deps) -> dict:
    if answer.button == "confirm":
        return {"opted_in": True}
    if answer.button == "edit":
        return {"registration_state": RegistrationState.NAME}
    raise InvalidAnswer


def normalise_phone(raw: str) -> str:
    """Convert to E.164, for example ``0911 22 33 44`` to ``+251911223344``."""
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("0") and len(digits) == 10:
        digits = "251" + digits[1:]
    if not 8 <= len(digits) <= 15 or digits.startswith("0"):
        raise InvalidAnswer("bad_phone")
    return "+" + digits


_READERS: dict[RegistrationState, Callable[[Answer, Deps], dict]] = {
    RegistrationState.CONSENT: _read_consent,
    RegistrationState.LANGUAGE: _enum_reader("lang", "language", Language),
    RegistrationState.NAME: _read_name,
    RegistrationState.GENDER: _enum_reader("gender", "gender", Gender),
    RegistrationState.BLOOD_TYPE: _enum_reader("bt", "blood_type", BloodType),
    RegistrationState.DOB: _read_birth_date,
    RegistrationState.WEIGHT: _enum_reader("w", "weight_band", WeightBand),
    RegistrationState.LAST_DONATION: _read_last_donation,
    RegistrationState.AREA: _read_area,
    RegistrationState.PHONE: _read_phone,
    RegistrationState.REVIEW: _read_review,
}


# --- Asking questions ---


def _ask(donor: Donor, deps: Deps) -> None:
    """Send the question for the donor's current step."""
    language = donor.language
    chat_id = donor.telegram_chat_id
    step = donor.registration_state
    if step == RegistrationState.PHONE:
        deps.messenger.request_contact(chat_id, t("ask_phone", language))
        return
    text, buttons = {
        RegistrationState.CONSENT: lambda: (t("consent", language), keyboards.consent(language)),
        RegistrationState.LANGUAGE: lambda: (t("ask_language", language), keyboards.languages()),
        RegistrationState.NAME: lambda: (t("ask_name", language), None),
        RegistrationState.GENDER: lambda: (t("ask_gender", language), keyboards.genders(language)),
        RegistrationState.BLOOD_TYPE: lambda: (
            t("ask_blood_type", language),
            keyboards.blood_types(language),
        ),
        RegistrationState.DOB: lambda: (t("ask_dob", language), None),
        RegistrationState.WEIGHT: lambda: (t("ask_weight", language), keyboards.weights(language)),
        RegistrationState.LAST_DONATION: lambda: (
            t("ask_last_donation", language),
            keyboards.last_donations(language),
        ),
        RegistrationState.AREA: lambda: (t("ask_area", language), keyboards.areas(deps.areas)),
        RegistrationState.REVIEW: lambda: (_review_text(donor, deps), keyboards.review(language)),
        RegistrationState.DONE: lambda: (t("registered", language), None),
    }[step]()
    deps.messenger.send_text(chat_id, text, buttons)


def _review_text(donor: Donor, deps: Deps) -> str:
    language = donor.language
    unknown = donor.blood_type == BloodType.UNKNOWN
    return t(
        "review",
        language,
        name=donor.full_name,
        gender=t(donor.gender.value, language),
        blood_type=t("unknown_blood_type", language) if unknown else donor.blood_type.value,
        dob=f"{donor.date_of_birth:%d/%m/%Y}",
        weight=t(donor.weight_band.value, language),
        last_donation=t(donor.last_donation_band.value, language),
        area=deps.areas.areas[donor.area_id].name,
        phone=donor.phone,
    )
