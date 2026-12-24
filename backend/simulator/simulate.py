"""Synthetic donor and recruitment history simulator for DemLink (S04).

All data generated here is purely synthetic. Hidden donor traits
(``reliability``, ``prefers_morning``) are kept strictly separate from donor
records and ML features to prevent target leakage.
"""

import csv
import json
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

from app.domain.enums import (
    AnswerSource,
    BloodType,
    BookingStatus,
    ContactRole,
    DeliveryStatus,
    Gender,
    Intent,
    Language,
    LastDonationBand,
    RegistrationState,
    RequestStatus,
    Urgency,
    WaveSlotKind,
    WeightBand,
)
from app.domain.models import BloodRequest, Booking, Contact, Donor
from app.ml.features import FEATURE_NAMES, DonorHistory, showup_features
from app.services.areas import AreaMap
from app.services.compatibility import accepted_donor_types

_DEFAULT_CONFIG_PATH = Path(__file__).parent / "config.yaml"

CSV_COLUMNS: list[str] = [
    "request_id",
    "donor_id",
    "sent_at",
    "blood_type",
    "area_id",
    "urgency",
    *FEATURE_NAMES,
    "intent",
    "outcome",
    "donated",
]


@dataclass(frozen=True)
class HiddenTraits:
    """Latent donor traits used only by the simulator, never exposed to ML."""

    reliability: float
    prefers_morning: bool


@dataclass
class SimulationResult:
    """In-memory output of a synthetic history simulation run."""

    donors: list[Donor]
    hidden_traits: dict[str, HiddenTraits]
    requests: list[BloodRequest]
    contacts: list[Contact]
    bookings: list[Booking]
    rows: list[dict[str, Any]]


def load_sim_config(path: Path | str | None = None) -> dict[str, Any]:
    """Load simulator YAML configuration."""
    target = Path(path) if path is not None else _DEFAULT_CONFIG_PATH
    with target.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Simulator config must be a mapping: {target}")
    return data


def _weighted_choice(rng: random.Random, weights: dict[str, float]) -> str:
    keys = list(weights.keys())
    vals = [float(weights[k]) for k in keys]
    return rng.choices(keys, weights=vals, k=1)[0]


def make_donor(
    rng: random.Random,
    index: int,
    area_ids: list[str],
    config: dict[str, Any],
    reference_date: date,
    chat_id_base: int = 900_000_000,
) -> tuple[Donor, HiddenTraits]:
    """Create a single synthetic registered donor and its hidden traits."""
    chat_id = chat_id_base + index
    donor_id = f"tg-{chat_id}"
    bt_str = _weighted_choice(rng, config["blood_type_shares"])
    blood_type = BloodType(bt_str)
    gender = rng.choice([Gender.MALE, Gender.FEMALE])
    language = rng.choice([Language.EN, Language.AM])
    age = rng.randint(int(config["age_min"]), int(config["age_max"]))
    dob = date(reference_date.year - age, rng.randint(1, 12), rng.randint(1, 28))
    past_donations = int(rng.choice(config["past_donations_choices"]))
    area_id = rng.choice(area_ids)

    if past_donations == 0:
        last_donation_date = None
        last_donation_band = LastDonationBand.NEVER
    else:
        days_ago = rng.randint(95, 730)
        last_donation_date = reference_date - timedelta(days=days_ago)
        last_donation_band = (
            LastDonationBand.THREE_TO_SIX_MONTHS
            if days_ago <= 180
            else LastDonationBand.OVER_6_MONTHS
        )

    now_dt = datetime(
        reference_date.year, reference_date.month, reference_date.day, 8, 0, tzinfo=timezone.utc
    )
    donor = Donor(
        donor_id=donor_id,
        telegram_chat_id=chat_id,
        opted_in=True,
        consent_at=now_dt - timedelta(days=rng.randint(30, 365)),
        full_name=f"Sim Donor {index:04d}",
        gender=gender,
        blood_type=blood_type,
        date_of_birth=dob,
        weight_band=WeightBand.AT_LEAST_45,
        last_donation_band=last_donation_band,
        last_donation_band_at=now_dt - timedelta(days=rng.randint(30, 180)),
        last_donation_date=last_donation_date,
        past_donations=past_donations,
        area_id=area_id,
        phone=f"+2519{index:08d}",
        language=language,
        registration_state=RegistrationState.DONE,
        reachable=True,
        created_at=now_dt - timedelta(days=365),
        updated_at=now_dt,
    )

    reliability = rng.betavariate(
        float(config["reliability_beta_alpha"]),
        float(config["reliability_beta_beta"]),
    )
    prefers_morning = rng.random() < float(config["morning_preference_prob"])
    return donor, HiddenTraits(reliability=reliability, prefers_morning=prefers_morning)


def show_up_probability(
    traits: HiddenTraits,
    distance_km: float,
    is_morning: bool,
    is_urgent: bool,
    past_donations: int,
    config: dict[str, Any],
) -> float:
    """Compute a donor's latent probability of donating if invited."""
    scale = float(config["distance_scale_km"])
    dist_penalty = float(config["distance_weight"]) * (distance_km / scale if scale > 0 else 0.0)
    morning_effect = (
        float(config["morning_match_bonus"])
        if is_morning == traits.prefers_morning
        else float(config["morning_mismatch_penalty"])
    )
    urgency_effect = float(config["urgency_bonus"]) if is_urgent else 0.0
    exp_effect = min(
        float(config["experience_bonus_cap"]),
        past_donations * float(config["experience_bonus_per_donation"]),
    )
    raw = traits.reliability - dist_penalty + morning_effect + urgency_effect + exp_effect
    lo = float(config["min_showup_prob"])
    hi = float(config["max_showup_prob"])
    return max(lo, min(hi, raw))


def simulate_contact(
    rng: random.Random,
    donor: Donor,
    traits: HiddenTraits,
    request: BloodRequest,
    sent_at: datetime,
    centre_area_id: str,
    area_map: AreaMap,
    history: DonorHistory,
    config: dict[str, Any],
) -> tuple[Contact, Booking | None, dict[str, Any]]:
    """Simulate a single contact, response, booking, and donation outcome."""
    features = showup_features(donor, request, sent_at, centre_area_id, area_map, history)
    prob = show_up_probability(
        traits=traits,
        distance_km=features["distance_km"],
        is_morning=features["is_morning"] >= 0.5,
        is_urgent=features["is_urgent"] >= 0.5,
        past_donations=donor.past_donations,
        config=config,
    )

    came = rng.random() < prob
    if came:
        intent = Intent.YES
        role = ContactRole.PRIMARY
        answered_at = sent_at + timedelta(minutes=rng.randint(5, 180))
        deferred = rng.random() < float(config["deferral_prob"])
        outcome = BookingStatus.DEFERRED if deferred else BookingStatus.DONATED
        donated = 0 if deferred else 1
        booking = Booking(
            booking_id=f"b-{request.request_id}-{donor.donor_id}",
            donor_id=donor.donor_id,
            request_id=request.request_id,
            slot_time=request.deadline,
            status=outcome,
            outcome_recorded_by="simulator",
            outcome_recorded_at=request.deadline + timedelta(hours=2),
            created_at=answered_at,
            updated_at=request.deadline + timedelta(hours=2),
        )
    else:
        intent = rng.choice([Intent.NO, Intent.LATER, Intent.NONE])
        role = ContactRole.NONE
        answered_at = (
            sent_at + timedelta(minutes=rng.randint(10, 240))
            if intent != Intent.NONE
            else None
        )
        outcome = BookingStatus.NO_SHOW
        donated = 0
        booking = None

    contact = Contact(
        request_id=request.request_id,
        donor_id=donor.donor_id,
        wave_number=1,
        wave_slot_kind=WaveSlotKind.EXPLOIT,
        sent_at=sent_at,
        delivery_status=DeliveryStatus.SENT,
        show_up_score=round(prob, 4),
        model_version="simulator-v1",
        features=features,
        answer_source=AnswerSource.BUTTON if answered_at else None,
        intent=intent,
        role=role,
        answered_at=answered_at,
    )

    row: dict[str, Any] = {
        "request_id": request.request_id,
        "donor_id": donor.donor_id,
        "sent_at": sent_at.isoformat(),
        "blood_type": donor.blood_type.value if donor.blood_type else "",
        "area_id": donor.area_id or "",
        "urgency": request.urgency.value,
        **features,
        "intent": intent.value,
        "outcome": outcome.value,
        "donated": donated,
    }
    return contact, booking, row


def simulate_history(
    n_donors: int,
    n_requests: int,
    seed: int,
    area_map: AreaMap,
    centre_id: str = "bole_centre",
    centre_area_id: str = "bole",
    config: dict[str, Any] | None = None,
    reference_date: date | None = None,
    chat_id_base: int = 900_000_000,
) -> SimulationResult:
    """Generate a reproducible synthetic dataset of donors, requests, contacts, and bookings."""
    cfg = config if config is not None else load_sim_config()
    rng = random.Random(seed)
    ref_date = reference_date or date(2026, 12, 1)
    area_ids = sorted(area_map.areas.keys())

    donors: list[Donor] = []
    hidden_traits: dict[str, HiddenTraits] = {}
    history_counts: dict[str, tuple[int, int]] = {}

    for i in range(1, n_donors + 1):
        donor, traits = make_donor(rng, i, area_ids, cfg, ref_date, chat_id_base=chat_id_base)
        donors.append(donor)
        hidden_traits[donor.donor_id] = traits
        history_counts[donor.donor_id] = (0, 0)

    requests: list[BloodRequest] = []
    contacts: list[Contact] = []
    bookings: list[Booking] = []
    rows: list[dict[str, Any]] = []

    bt_list = list(cfg["blood_type_shares"].keys())
    bt_weights = [float(cfg["blood_type_shares"][k]) for k in bt_list]
    max_per_req = int(cfg["max_contacts_per_request"])

    for r_idx in range(1, n_requests + 1):
        bt = BloodType(rng.choices(bt_list, weights=bt_weights, k=1)[0])
        urgency = Urgency.URGENT if rng.random() < 0.35 else Urgency.NORMAL
        units_needed = rng.randint(1, 3)
        confirm_target = units_needed + 1
        days_back = rng.randint(1, 180)
        deadline_hour = 9 if rng.random() < 0.5 else 14
        deadline = datetime(
            ref_date.year, ref_date.month, ref_date.day, deadline_hour, 0, tzinfo=timezone.utc
        ) - timedelta(days=days_back)
        sent_at = deadline - timedelta(hours=12 if urgency == Urgency.NORMAL else 6)
        req_id = f"sim-req-{seed}-{r_idx:04d}"

        accepted = accepted_donor_types(bt)
        req = BloodRequest(
            request_id=req_id,
            requester="simulator",
            centre_id=centre_id,
            blood_type=bt,
            accepted_donor_types=accepted,
            units_needed=units_needed,
            urgency=urgency,
            buffer_factor=round(confirm_target / units_needed, 2),
            confirm_target=confirm_target,
            deadline=deadline,
            status=RequestStatus.COMPLETED,
            created_at=sent_at - timedelta(minutes=15),
            updated_at=deadline + timedelta(hours=2),
        )
        requests.append(req)

        eligible = [d for d in donors if d.blood_type in accepted]
        if not eligible:
            continue
        k = min(len(eligible), max(1, rng.randint(1, max_per_req)))
        chosen = rng.sample(eligible, k=k)

        donated_count = 0
        for donor in chosen:
            prior_c, prior_d = history_counts[donor.donor_id]
            hist = DonorHistory(prior_contacts=prior_c, prior_donations=prior_d)
            contact, booking, row = simulate_contact(
                rng=rng,
                donor=donor,
                traits=hidden_traits[donor.donor_id],
                request=req,
                sent_at=sent_at,
                centre_area_id=centre_area_id,
                area_map=area_map,
                history=hist,
                config=cfg,
            )
            contacts.append(contact)
            rows.append(row)
            if booking is not None:
                bookings.append(booking)
            donated = int(row["donated"])
            donated_count += donated
            history_counts[donor.donor_id] = (prior_c + 1, prior_d + donated)

        if donated_count > 0:
            requests[-1] = req.model_copy(update={"units_donated": donated_count})

    return SimulationResult(
        donors=donors,
        hidden_traits=hidden_traits,
        requests=requests,
        contacts=contacts,
        bookings=bookings,
        rows=rows,
    )


def export_history_csv(rows: list[dict[str, Any]], path: Path | str) -> Path:
    """Write simulated contact history rows to a CSV file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return target


def save_hidden_traits(
    traits: dict[str, HiddenTraits], path: Path | str
) -> Path:
    """Persist latent donor traits separately from the operational database."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        donor_id: {
            "reliability": round(t.reliability, 6),
            "prefers_morning": t.prefers_morning,
        }
        for donor_id, t in traits.items()
    }
    target.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return target
