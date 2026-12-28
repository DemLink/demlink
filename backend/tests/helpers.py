"""Small builders shared by the tests."""

from datetime import date, datetime, timedelta

from app.deps import Deps
from app.domain.enums import (
    AnswerSource,
    BloodType,
    Intent,
    LastDonationBand,
    RegistrationState,
    RequestStatus,
    Urgency,
    WaveSlotKind,
    WeightBand,
)
from app.domain.models import BloodRequest, Contact, Donor, StaffUser
from app.ml.campaign_model import CAMPAIGN_FEATURES

STAFF = StaffUser(user_id="alice", groups=["bank_staff"])
RID = "r-1a2b3c4d"


def add_campaign_model(deps: Deps, **changes) -> dict:
    """Store a campaign model that expects fewer donations where more donors live.

    The rule score prefers the opposite, so tests can tell the two apart.
    """
    size = len(CAMPAIGN_FEATURES)
    coef = [0.0] * size
    coef[CAMPAIGN_FEATURES.index("eligible_donors_type")] = -0.1
    coef[CAMPAIGN_FEATURES.index("is_weekend")] = 0.2
    model = {
        "kind": "campaign",
        "features": list(CAMPAIGN_FEATURES),
        "mean": [0.0] * size,
        "scale": [1.0] * size,
        "coef": coef,
        "intercept": 2.0,
        **changes,
    }
    deps.model_store.save("campaign", model)
    return model


def add_donor(deps: Deps, chat_id: int, **extra) -> Donor:
    """Store an eligible O- donor who lives in Bole."""
    values = {
        "donor_id": f"tg-{chat_id}",
        "telegram_chat_id": chat_id,
        "opted_in": True,
        "full_name": f"Donor Number{chat_id}",
        "blood_type": BloodType.O_NEG,
        "date_of_birth": date(1996, 1, 1),
        "weight_band": WeightBand.AT_LEAST_45,
        "last_donation_band": LastDonationBand.NEVER,
        "area_id": "bole",
        "phone": f"+2519000{chat_id:05d}",
        "registration_state": RegistrationState.DONE,
    }
    donor = Donor(**{**values, **extra})
    deps.repos.donors.put(donor)
    return donor


def add_request(
    deps: Deps, status: RequestStatus = RequestStatus.RECRUITING, **extra
) -> BloodRequest:
    """Store a request that is due tomorrow at 16:00 Addis Ababa time."""
    now = deps.clock.now()
    values = {
        "request_id": RID,
        "requester": "alice",
        "centre_id": "bole_centre",
        "blood_type": BloodType.O_NEG,
        "accepted_donor_types": [BloodType.O_NEG],
        "units_needed": 4,
        "urgency": Urgency.URGENT,
        "buffer_factor": 2.0,
        "confirm_target": 8,
        "deadline": now.replace(hour=13, minute=0) + timedelta(days=1),
        "status": status,
        "created_at": now,
    }
    request = BloodRequest(**{**values, **extra})
    deps.repos.requests.create(request)
    return request


def add_contact(deps: Deps, chat_id: int, request_id: str = RID, **extra) -> Contact:
    """Store an invitation without an answer."""
    values = {
        "request_id": request_id,
        "donor_id": f"tg-{chat_id}",
        "wave_number": 1,
        "wave_slot_kind": WaveSlotKind.EXPLOIT,
        "sent_at": deps.clock.now(),
        "show_up_score": 0.5,
        "model_version": "baseline",
    }
    contact = Contact(**{**values, **extra})
    assert deps.repos.contacts.create(contact)
    return contact


def add_yes(
    deps: Deps, chat_id: int, answered_minute: int, slot: datetime | None = None, **extra
) -> Contact:
    """Store a donor and an invitation answered with yes and a chosen time."""
    add_donor(deps, chat_id)
    default_slot = deps.clock.now().replace(hour=7, minute=0) + timedelta(days=1)  # 10:00 local
    return add_contact(
        deps,
        chat_id,
        intent=Intent.YES,
        answer_source=AnswerSource.BUTTON,
        answered_at=deps.clock.now() + timedelta(minutes=answered_minute),
        chosen_slot=slot or default_slot,
        **extra,
    )


def contact_of(deps: Deps, chat_id: int, request_id: str = RID) -> Contact:
    return deps.repos.contacts.get(request_id, f"tg-{chat_id}")


def booking_of(deps: Deps, chat_id: int, request_id: str = RID):
    return deps.repos.bookings.get(f"b-{request_id}-tg-{chat_id}")


def queued_steps(deps: Deps, request_id: str = RID, within: timedelta = timedelta(0)) -> list[str]:
    """Steps of the pending wake-ups that are due within ``within``."""
    due = deps.scheduler.due(deps.clock.now() + within)
    return [job.step for _, job in due if job.request_id == request_id]
