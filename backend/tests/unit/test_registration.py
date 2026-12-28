"""Registration form, opt-out and opt-in, driven like a real chat."""

from datetime import date

import pytest

from app.bot import keyboards
from app.bot.templates import _ENGLISH, t
from app.domain.enums import (
    BloodType,
    Gender,
    Language,
    LastDonationBand,
    RegistrationState,
    WeightBand,
)
from app.services.registration import InvalidAnswer, normalise_phone


def _donor(deps, chat_id=1001):
    return deps.repos.donors.get_by_chat(chat_id)


def _to_birth_date(donor) -> None:
    donor.text("/start")
    for data in ("reg:agree", "reg:lang:en"):
        donor.tap(data)
    donor.text("Hana Bekele")
    donor.tap("reg:gender:female")
    donor.tap("reg:bt:O-")


def test_full_registration(deps, donor_chat, messenger, clock) -> None:
    donor_chat(1001).register(blood_type="O-", area="yeka", birth_date="12/04/1999")
    donor = _donor(deps)
    assert donor.registration_state == RegistrationState.DONE
    assert donor.opted_in is True
    assert donor.consent_at == donor.last_donation_band_at == clock.now()
    assert donor.full_name == "Test Donor"
    assert donor.gender == Gender.MALE
    assert donor.language == Language.EN
    assert donor.blood_type == BloodType.O_NEG
    assert donor.date_of_birth == date(1999, 4, 12)
    assert donor.weight_band == WeightBand.AT_LEAST_45
    assert donor.last_donation_band == LastDonationBand.NEVER
    assert donor.area_id == "yeka"
    assert donor.phone == "+251900000001"
    assert len(messenger.to(1001)) == 12  # 11 questions and the final message
    review = messenger.to(1001)[-2]["text"]
    for expected in ("Test Donor", "Male", "O-", "12/04/1999", "45 kg or more", "Never", "Yeka"):
        assert expected in review


def test_not_opted_in_before_confirmation(deps, donor_chat) -> None:
    donor = donor_chat(1001)
    _to_birth_date(donor)
    assert _donor(deps).opted_in is False


def test_resume_at_the_same_step(deps, donor_chat, messenger) -> None:
    donor = donor_chat(1001)
    donor.text("/start")
    donor.tap("reg:agree")
    donor.tap("reg:lang:en")
    donor.text("Hana Bekele")
    donor.tap("reg:gender:female")
    donor.text("hello, I am back")
    assert messenger.last_text(1001) == t("ask_blood_type")
    donor.text("/start")
    assert messenger.last_text(1001) == t("ask_blood_type")
    assert _donor(deps).registration_state == RegistrationState.BLOOD_TYPE


@pytest.mark.parametrize(
    "text", ["31/02/2000", "23/12/2026", "01/01/2015", "01/01/1900", "1999-04-12", "soon", ""]
)
def test_bad_birth_date_repeats_the_question(deps, donor_chat, messenger, text) -> None:
    donor = donor_chat(1001)
    _to_birth_date(donor)
    donor.text(text)
    assert [m["text"] for m in messenger.to(1001)[-2:]] == [t("bad_input"), t("ask_dob")]
    assert _donor(deps).registration_state == RegistrationState.DOB


@pytest.mark.parametrize("text", ["12/04/1999", "12-4-1999", " 12/4/1999 "])
def test_accepted_birth_date_formats(deps, donor_chat, text) -> None:
    donor = donor_chat(1001)
    _to_birth_date(donor)
    donor.text(text)
    assert _donor(deps).date_of_birth == date(1999, 4, 12)


@pytest.mark.parametrize("name", ["A", "x" * 81, "Hana 2", "Hana 😀", "   "])
def test_bad_names(deps, donor_chat, name) -> None:
    donor = donor_chat(1001)
    donor.text("/start")
    donor.tap("reg:agree")
    donor.tap("reg:lang:en")
    donor.text(name)
    assert _donor(deps).registration_state == RegistrationState.NAME


@pytest.mark.parametrize("name", ["Hana Bekele", "O'Neil-Smith", "ሐና በቀለ"])
def test_good_names(deps, donor_chat, name) -> None:
    donor = donor_chat(1001)
    donor.text("/start")
    donor.tap("reg:agree")
    donor.tap("reg:lang:am")
    donor.text(name)
    assert _donor(deps).full_name == name


def _to_phone(donor) -> None:
    _to_birth_date(donor)
    donor.text("12/04/1999")
    for data in ("reg:w:45_or_more", "reg:ld:never", "reg:area:bole"):
        donor.tap(data)


def test_contact_of_another_person_is_rejected(deps, donor_chat, messenger) -> None:
    donor = donor_chat(1001)
    _to_phone(donor)
    donor.contact("+251911111111", user_id=999)
    assert _donor(deps).registration_state == RegistrationState.PHONE
    assert _donor(deps).phone is None
    assert messenger.to(1001)[-2]["text"] == t("bad_phone")
    donor.text("+251911111111")  # typed numbers cannot be verified
    assert _donor(deps).phone is None


def test_edit_restarts_from_the_name(deps, donor_chat) -> None:
    donor = donor_chat(1001)
    _to_phone(donor)
    donor.contact("0911223344")
    assert _donor(deps).phone == "+251911223344"
    donor.tap("reg:edit")
    assert _donor(deps).registration_state == RegistrationState.NAME
    assert _donor(deps).opted_in is False


def test_old_button_does_not_change_an_earlier_answer(deps, donor_chat) -> None:
    donor = donor_chat(1001)
    _to_birth_date(donor)
    donor.tap("reg:bt:A+")
    assert _donor(deps).blood_type == BloodType.O_NEG
    donor_chat(1002).register()
    donor_chat(1002).tap("reg:edit")
    assert _donor(deps, 1002).registration_state == RegistrationState.DONE


def test_stop_and_start(deps, donor_chat, messenger) -> None:
    donor = donor_chat(1001)
    _to_birth_date(donor)
    donor.text("STOP")
    assert _donor(deps).opted_in is False
    assert _donor(deps).registration_state == RegistrationState.DOB

    done = donor_chat(1002)
    done.register()
    done.text("/stop")
    assert _donor(deps, 1002).opted_in is False
    before = len(messenger.to(1002))
    done.text("START")
    assert _donor(deps, 1002).opted_in is True
    assert messenger.last_text(1002) == t("welcome_back")
    assert len(messenger.to(1002)) == before + 1


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0911 22 33 44", "+251911223344"),
        ("251911223344", "+251911223344"),
        ("+447700900123", "+447700900123"),
    ],
)
def test_phone_formats(raw, expected) -> None:
    assert normalise_phone(raw) == expected


def test_phone_rejects_nonsense() -> None:
    with pytest.raises(InvalidAnswer):
        normalise_phone("12")


def test_all_buttons_fit_the_telegram_limit(deps, clock) -> None:
    """``Button`` refuses more than 64 bytes, so building every keyboard is the test."""
    for language in (*Language, None):
        rows = [
            *keyboards.consent(language),
            *keyboards.languages(),
            *keyboards.genders(language),
            *keyboards.blood_types(language),
            *keyboards.weights(language),
            *keyboards.last_donations(language),
            *keyboards.areas(deps.areas),
            *keyboards.review(language),
            *keyboards.invite(language, "r-1a2b3c4d"),
            *keyboards.slots("r-1a2b3c4d", [clock.now()]),
            *keyboards.reconfirm(language, "r-1a2b3c4d"),
        ]
        assert all(len(b.data.encode()) <= 64 for row in rows for b in row)


def test_amharic_falls_back_to_english() -> None:
    for key in _ENGLISH:
        if "{" not in _ENGLISH[key]:
            assert t(key, Language.AM)
