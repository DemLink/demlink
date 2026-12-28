"""Button rows for the bot. Callback formats are listed in docs/05-api-spec.md section 4.1."""

from datetime import datetime

from app.bot.templates import LANGUAGE_NAMES, t
from app.domain.enums import BloodType, Gender, Language, LastDonationBand, WeightBand
from app.domain.models import Button
from app.localtime import to_local
from app.services.areas import AreaMap

Rows = list[list[Button]]


def consent(language: Language | None) -> Rows:
    return [[Button(label=t("consent_button", language), data="reg:agree")]]


def languages() -> Rows:
    return [
        [Button(label=LANGUAGE_NAMES[lang], data=f"reg:lang:{lang.value}") for lang in Language]
    ]


def genders(language: Language | None) -> Rows:
    return [[Button(label=t(g.value, language), data=f"reg:gender:{g.value}") for g in Gender]]


def blood_types(language: Language | None) -> Rows:
    known = [b for b in BloodType if b != BloodType.UNKNOWN]
    buttons = [Button(label=b.value, data=f"reg:bt:{b.value}") for b in known]
    unknown = Button(label=t("unknown_blood_type", language), data="reg:bt:unknown")
    return [buttons[:4], buttons[4:], [unknown]]


def weights(language: Language | None) -> Rows:
    return [[Button(label=t(w.value, language), data=f"reg:w:{w.value}") for w in WeightBand]]


def last_donations(language: Language | None) -> Rows:
    return [
        [Button(label=t(band.value, language), data=f"reg:ld:{band.value}")]
        for band in LastDonationBand
    ]


def areas(area_map: AreaMap) -> Rows:
    buttons = [Button(label=a.name, data=f"reg:area:{a.id}") for a in area_map.areas.values()]
    return [buttons[i : i + 2] for i in range(0, len(buttons), 2)]


def review(language: Language | None) -> Rows:
    return [
        [
            Button(label=t("confirm_button", language), data="reg:confirm"),
            Button(label=t("edit_button", language), data="reg:edit"),
        ]
    ]


def invite(language: Language | None, request_id: str) -> Rows:
    return [
        [
            Button(label=t("yes_button", language), data=f"ans:yes:{request_id}"),
            Button(label=t("no_button", language), data=f"ans:no:{request_id}"),
        ]
    ]


def slots(request_id: str, times: list[datetime]) -> Rows:
    """One button per slot. The local start time identifies the slot."""
    return [
        [Button(label=f"{to_local(at):%H:%M}", data=f"slot:{request_id}:{to_local(at):%H%M}")]
        for at in times
    ]


def reconfirm(language: Language | None, request_id: str) -> Rows:
    return [
        [
            Button(label=t("reconfirm_yes_button", language), data=f"rc:yes:{request_id}"),
            Button(label=t("reconfirm_no_button", language), data=f"rc:no:{request_id}"),
        ]
    ]
