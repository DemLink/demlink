"""All texts the bot sends, keyed by template and language.

English is complete. Amharic texts still have to be written and checked by a
fluent speaker, and the consent text needs review by the blood bank (OQ-14).
Until then a missing Amharic text falls back to English.
"""

from app.domain.enums import Language

_ENGLISH: dict[str, str] = {
    # Registration
    "consent": (
        "Welcome to DemLink. We help the blood bank find potential blood donors in Addis Ababa.\n\n"
        "If you agree, we store your name, phone number, gender, blood type, date of birth, "
        "weight group, last donation and area. Only blood bank staff see them, to invite you "
        "when your blood type is needed. Medical staff decide at the centre if you can donate.\n\n"
        "Send STOP at any time and we will not contact you again.\n"
        "(Draft consent text, not yet approved.)"
    ),
    "consent_button": "I agree",
    "ask_language": "Which language do you prefer?",
    "ask_name": "What is your full name?",
    "ask_gender": "What is your gender?",
    "male": "Male",
    "female": "Female",
    "ask_blood_type": "What is your blood type?",
    "unknown_blood_type": "I don't know",
    "ask_dob": "What is your date of birth? Please write it as DD/MM/YYYY, for example 25/03/1998.",
    "ask_weight": "What is your weight?",
    "under_45": "Under 45 kg",
    "45_or_more": "45 kg or more",
    "ask_last_donation": "When did you last donate blood?",
    "never": "Never",
    "under_3_months": "Less than 3 months ago",
    "3_to_6_months": "3 to 6 months ago",
    "over_6_months": "More than 6 months ago",
    "ask_area": "Which area do you live in?",
    "ask_phone": "Please share your phone number with the button below.",
    "phone_button": "Share my phone number",
    "bad_phone": "Please use the button to share your own phone number.",
    "review": (
        "Please check your details:\n"
        "Name: {name}\nGender: {gender}\nBlood type: {blood_type}\nDate of birth: {dob}\n"
        "Weight: {weight}\nLast donation: {last_donation}\nArea: {area}\nPhone: {phone}"
    ),
    "confirm_button": "Confirm",
    "edit_button": "Edit",
    "registered": (
        "Thank you, you are registered as a potential donor. We will write to you when your "
        "blood type is needed. Send STOP at any time to stop messages."
    ),
    "stopped": "You will not receive more messages from us. Send START if you change your mind.",
    "stopped_with_booking": (
        "You will not receive more messages from us. You still have a donation time on {slot} at "
        "{centre}. If you cannot come, please tell the blood bank."
    ),
    "welcome_back": "Welcome back. You will receive our messages again.",
    "not_registered": "Please send /start to register first.",
    "bad_input": "Sorry, I did not understand that.",
    # Requests
    "request_invite": (
        "{blood_type} blood is needed at {centre} by {deadline}. Can you come to donate? "
        "Medical staff at the centre will check if you can donate."
    ),
    "yes_button": "Yes, I can come",
    "no_button": "No, not this time",
    "ask_slot": "Thank you! Which time suits you on {date}?",
    "slot_confirmed": (
        "Thank you. We noted {slot} at {centre}. Please eat and drink water before you come. "
        "If you cannot come, press No above."
    ),
    "no_thanks": "Thank you for telling us. We may write to you another time.",
    "later_thanks": "Thank you. You can still press Yes above if you can come for this request.",
    "standby_notice": (
        "Thank you! We have enough donors for now. We may call you if someone cancels."
    ),
    "standby_kept": "You are on the standby list. We will write to you if we need you.",
    "promoted": "A place is free now. Please come on {slot} to {centre}. Can you still come?",
    "reconfirm": "Are you still coming on {slot} to {centre}?",
    "reconfirm_yes_button": "Yes, I am coming",
    "reconfirm_no_button": "No, I cannot come",
    "reconfirmed": "Great, see you on {slot} at {centre}. Thank you!",
    "booking_cancelled": "Thank you for telling us. We cancelled your time.",
    "request_closed": "This request is closed. Thank you for your answer!",
    "request_cancelled": "This request was cancelled. You do not need to come. Thank you!",
    "no_open_request": "Thank you. We have no open request for you right now.",
    "no_slots_left": "Thank you! There is no donation time left before the deadline.",
    "unclear_ack": "Thank you. Our staff will read your message.",
}

# TODO(OQ-14): Amharic texts, to be written and reviewed by a fluent speaker.
_AMHARIC: dict[str, str] = {}

_TEXTS = {Language.EN: _ENGLISH, Language.AM: _AMHARIC}

# Shown on the language question itself, so they are the same in both languages.
LANGUAGE_NAMES = {Language.EN: "English", Language.AM: "\u12a0\u121b\u122d\u129b"}


def t(key: str, language: Language | None = None, **values: object) -> str:
    """Return the text for ``key``, in English when no translation exists."""
    text = _TEXTS[language or Language.EN].get(key) or _ENGLISH[key]
    return text.format(**values)
