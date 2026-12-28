"""Simulated history of finished blood requests.

Requests run one after another in time, with the real eligibility rules and
the real feature code. Donor records change after every request, so later
requests see an honest past: recent contacts, donations and no-shows.
"""

import random
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta
from typing import Any

from app.domain.enums import (
    AnswerSource,
    BookingStatus,
    ContactRole,
    Intent,
    RequestStatus,
    Urgency,
    WaveSlotKind,
)
from app.domain.models import BloodRequest, Booking, Contact, Donor
from app.localtime import LOCAL_TZ, local_date, to_local, to_utc
from app.ml.features import DonorHistory, showup_features
from app.ports.repositories import Repositories
from app.rules import confirm_target, is_potential_donor
from app.services.areas import AreaMap
from app.services.compatibility import accepted_donor_types
from simulator.behaviour import Behaviour, show_up_probability, simulate_contact
from simulator.config import SimConfig
from simulator.donors import HiddenTraits, make_donor

BASELINE_VERSION = "baseline"
_STAFF_ID = "simulator"
_DEADLINE_HOURS = (11, 16)  # local time, one morning and one afternoon choice


@dataclass
class SimulatedWorld:
    """Everything one simulation run produced."""

    donors: dict[str, Donor] = field(default_factory=dict)
    traits: dict[str, HiddenTraits] = field(default_factory=dict)
    requests: list[BloodRequest] = field(default_factory=list)
    contacts: list[Contact] = field(default_factory=list)
    bookings: list[Booking] = field(default_factory=list)

    def save(self, repos: Repositories) -> None:
        """Write all records through the normal repositories."""
        for donor in self.donors.values():
            repos.donors.put(donor)
        for request in self.requests:
            repos.requests.create(request)
        for contact in self.contacts:
            repos.contacts.create(contact)
        for booking in self.bookings:
            repos.bookings.create(booking)


@dataclass(frozen=True)
class SimulationSettings:
    """Fixed inputs shared by all requests of one run."""

    cfg: SimConfig
    areas: AreaMap
    rules_cfg: dict[str, Any]
    prior_yes_rate: float


def simulate_history(
    settings: SimulationSettings,
    n_donors: int,
    n_requests: int,
    seed: int,
    end: datetime,
    first_donor: int = 1,
    first_request: int = 1,
) -> SimulatedWorld:
    """Create donors and ``n_requests`` completed requests that end before ``end``.

    The same arguments always give the same result.
    """
    rng = random.Random(seed)
    cfg = settings.cfg
    start = end - timedelta(days=cfg.history_days)
    world = SimulatedWorld()
    area_ids = sorted(settings.areas.areas)
    for index in range(first_donor, first_donor + n_donors):
        donor, traits = make_donor(index, rng, cfg, area_ids, registered_at=start)
        world.donors[donor.donor_id] = donor
        world.traits[donor.donor_id] = traits

    # The last deadline is at least a day before ``end``: every request is finished.
    usable_days = cfg.history_days - 5
    offsets = sorted(rng.uniform(0, usable_days) for _ in range(n_requests))
    histories: dict[str, DonorHistory] = defaultdict(
        lambda: DonorHistory(prior_yes_rate=settings.prior_yes_rate)
    )
    for number, offset in enumerate(offsets, start=first_request):
        request = _make_request(rng, settings, number, start + timedelta(days=offset))
        _run_request(rng, settings, world, histories, request)
    return world


def _make_request(
    rng: random.Random, settings: SimulationSettings, number: int, around: datetime
) -> BloodRequest:
    cfg = settings.cfg
    urgency = Urgency.URGENT if rng.random() < cfg.urgent_share else Urgency.NORMAL
    blood_type = rng.choices(
        list(cfg.blood_type_shares), weights=list(cfg.blood_type_shares.values())
    )[0]
    units = rng.randint(cfg.units_min, cfg.units_max)
    buffer = float(settings.rules_cfg["buffer_factor"][urgency.value])

    created_day = local_date(around)
    created = datetime.combine(created_day, time(rng.randint(8, 18), rng.randint(0, 59)), LOCAL_TZ)
    days_ahead = 1 if urgency == Urgency.URGENT else rng.randint(1, 3)
    deadline = datetime.combine(
        created_day + timedelta(days=days_ahead), time(rng.choice(_DEADLINE_HOURS)), LOCAL_TZ
    )
    return BloodRequest(
        request_id=f"r-sim{number:05d}",
        requester=_STAFF_ID,
        centre_id=rng.choice(sorted(settings.areas.centres)),
        blood_type=blood_type,
        accepted_donor_types=accepted_donor_types(blood_type),
        units_needed=units,
        urgency=urgency,
        buffer_factor=buffer,
        confirm_target=confirm_target(units, buffer),
        deadline=to_utc(deadline),
        search_radius_level=len(settings.areas.radius_steps_km) - 1,
        created_at=to_utc(created),
    )


def _run_request(
    rng: random.Random,
    settings: SimulationSettings,
    world: SimulatedWorld,
    histories: dict[str, DonorHistory],
    request: BloodRequest,
) -> None:
    """Recruit for one request and apply its results to the donors."""
    contacts, behaviours, waves = _recruit(rng, settings, world, histories, request)
    bookings = _book_and_attend(rng, settings, request, contacts, behaviours)
    donated = 0
    for contact in contacts.values():
        booking = bookings.get(contact.donor_id)
        histories[contact.donor_id] = _extend_history(histories[contact.donor_id], contact, booking)
        if booking and booking.status == BookingStatus.DONATED:
            donated += 1
            donor = world.donors[contact.donor_id]
            world.donors[contact.donor_id] = donor.model_copy(
                update={
                    "last_donation_date": local_date(booking.slot_time),
                    "past_donations": donor.past_donations + 1,
                }
            )
    world.contacts.extend(contacts.values())
    world.bookings.extend(bookings.values())
    world.requests.append(
        request.model_copy(
            update={
                "status": RequestStatus.COMPLETED,
                "current_wave": waves,
                "units_donated": donated,
                "updated_at": request.deadline + timedelta(hours=2),
            }
        )
    )


def _recruit(
    rng: random.Random,
    settings: SimulationSettings,
    world: SimulatedWorld,
    histories: dict[str, DonorHistory],
    request: BloodRequest,
) -> tuple[dict[str, Contact], dict[str, Behaviour], int]:
    """Send waves to the nearest eligible donors until enough of them say yes."""
    centre_area = settings.areas.centres[request.centre_id].area_id
    pause = timedelta(minutes=30 if request.urgency == Urgency.URGENT else 120)
    sent_at = request.created_at + timedelta(minutes=5)
    contacts: dict[str, Contact] = {}
    behaviours: dict[str, Behaviour] = {}
    yes_count = wave = 0

    while yes_count < request.confirm_target and sent_at < request.deadline - timedelta(hours=3):
        eligible = [
            donor
            for donor in world.donors.values()
            if is_potential_donor(
                donor,
                request,
                sent_at,
                contacted_for_request=set(contacts),
                active_booking_donor_ids=set(),
                allowed_area_ids=set(settings.areas.areas),
                rules_cfg=settings.rules_cfg,
            )[0]
        ]
        if not eligible:
            break
        eligible.sort(
            key=lambda d: (settings.areas.distance_km(d.area_id, centre_area), d.donor_id)
        )
        wave += 1
        for donor in eligible[: settings.cfg.wave_size]:
            behaviour = simulate_contact(
                show_up_probability(
                    donor, world.traits[donor.donor_id], request, settings.areas, settings.cfg
                ),
                rng,
                settings.cfg,
            )
            features = showup_features(
                donor, request, sent_at, histories[donor.donor_id], settings.areas
            )
            contacts[donor.donor_id] = _make_contact(
                rng, request, donor, wave, sent_at, features, behaviour, pause
            )
            behaviours[donor.donor_id] = behaviour
            yes_count += behaviour.answer == Intent.YES
            world.donors[donor.donor_id] = donor.model_copy(update={"last_contacted_at": sent_at})
        sent_at += pause
    return contacts, behaviours, wave


def _make_contact(
    rng: random.Random,
    request: BloodRequest,
    donor: Donor,
    wave: int,
    sent_at: datetime,
    features: dict[str, float],
    behaviour: Behaviour,
    pause: timedelta,
) -> Contact:
    answered = behaviour.answer != Intent.NONE
    delay = pause * rng.uniform(0.05, 0.95)
    return Contact(
        request_id=request.request_id,
        donor_id=donor.donor_id,
        wave_number=wave,
        wave_slot_kind=WaveSlotKind.EXPLOIT,
        sent_at=sent_at,
        show_up_score=round(1 / (1 + features["distance_km"]), 4),
        model_version=BASELINE_VERSION,
        features=features,
        answer_source=AnswerSource.BUTTON if answered else None,
        intent=behaviour.answer,
        answered_at=sent_at + delay if answered else None,
    )


def _book_and_attend(
    rng: random.Random,
    settings: SimulationSettings,
    request: BloodRequest,
    contacts: dict[str, Contact],
    behaviours: dict[str, Behaviour],
) -> dict[str, Booking]:
    """Give roles in order of answer, book the primaries and record what happened.

    When a primary cancels, the first standby donor takes the free place.
    """
    said_yes = sorted(
        (c for c in contacts.values() if c.intent == Intent.YES),
        key=lambda c: (c.answered_at, c.donor_id),
    )
    slots = _open_slots(settings.areas, request)
    waiting = list(said_yes)
    bookings: dict[str, Booking] = {}
    places = request.confirm_target
    while waiting and places > 0:
        contact = waiting.pop(0)
        behaviour = behaviours[contact.donor_id]
        slot = rng.choice(slots)
        contacts[contact.donor_id] = contact.model_copy(
            update={"role": ContactRole.PRIMARY, "chosen_slot": slot}
        )
        bookings[contact.donor_id] = _make_booking(request, contact, slot, behaviour)
        if not behaviour.cancels:
            places -= 1
    for contact in waiting:
        contacts[contact.donor_id] = contact.model_copy(update={"role": ContactRole.STANDBY})
    return bookings


def _make_booking(
    request: BloodRequest, contact: Contact, slot: datetime, behaviour: Behaviour
) -> Booking:
    if behaviour.cancels:
        status = BookingStatus.CANCELLED
    elif not behaviour.came:
        status = BookingStatus.NO_SHOW
    else:
        status = BookingStatus.DEFERRED if behaviour.deferred else BookingStatus.DONATED
    recorded = status != BookingStatus.CANCELLED
    return Booking(
        booking_id=f"b-{request.request_id}-{contact.donor_id}",
        donor_id=contact.donor_id,
        request_id=request.request_id,
        slot_time=slot,
        status=status,
        outcome_recorded_by=_STAFF_ID if recorded else None,
        outcome_recorded_at=request.deadline + timedelta(hours=1) if recorded else None,
        created_at=contact.answered_at,
        updated_at=request.deadline + timedelta(hours=1),
    )


def _open_slots(areas: AreaMap, request: BloodRequest) -> list[datetime]:
    """Slot start times on the deadline day that lie before the deadline."""
    deadline = to_local(request.deadline)
    starts = [slot.split("-")[0] for slot in areas.centres[request.centre_id].slots]
    times = [datetime.combine(deadline.date(), time.fromisoformat(s), LOCAL_TZ) for s in starts]
    return [to_utc(t) for t in times if t < deadline] or [request.deadline]


def _extend_history(
    history: DonorHistory, contact: Contact, booking: Booking | None
) -> DonorHistory:
    """Add one finished request to a donor's running totals.

    The contact cooldown is longer than any simulated request, so a donor is
    never contacted again before the earlier request is over.
    """
    attended = booking is not None and booking.status != BookingStatus.CANCELLED
    return replace(
        history,
        contacts=history.contacts + 1,
        answers=history.answers + (contact.intent != Intent.NONE),
        yes_answers=history.yes_answers + (contact.intent == Intent.YES),
        bookings=history.bookings + attended,
        no_shows=history.no_shows + (attended and booking.status == BookingStatus.NO_SHOW),
        donations=history.donations + (attended and booking.status == BookingStatus.DONATED),
    )
