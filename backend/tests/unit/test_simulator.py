"""The simulator must follow the documented model and produce honest training data."""

import json
import random
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean

import pytest

from app.domain.enums import BloodType, BookingStatus, ContactRole, Intent, RequestStatus, Urgency
from app.domain.models import BloodRequest
from app.localtime import local_date, to_local
from app.ml.dataset import CSV_COLUMNS, build_training_rows, export_history_csv
from app.ml.features import DonorHistory, showup_features
from app.recruitment_config import load_recruitment_config
from app.rules import load_rules_config
from app.services.areas import load_area_map
from simulator.behaviour import show_up_probability, simulate_contact
from simulator.config import load_sim_config
from simulator.donors import HiddenTraits, load_hidden_traits, make_donor, save_hidden_traits
from simulator.history import SimulationSettings, simulate_history

END = datetime(2026, 12, 22, tzinfo=timezone.utc)
CFG = load_sim_config()
AREAS = load_area_map()
RULES = load_rules_config()
SETTINGS = SimulationSettings(
    cfg=CFG,
    areas=AREAS,
    rules_cfg=RULES,
    prior_yes_rate=load_recruitment_config().prior_yes_rate,
)


@pytest.fixture(scope="module")
def world():
    """One full-size history, shared by the read-only tests below."""
    return simulate_history(SETTINGS, n_donors=1000, n_requests=250, seed=42, end=END)


def _request(urgency: Urgency = Urgency.NORMAL, local_hour: int = 11) -> BloodRequest:
    return BloodRequest(
        request_id="r-1",
        requester="t",
        centre_id="bole_centre",
        blood_type=BloodType.O_POS,
        units_needed=1,
        urgency=urgency,
        buffer_factor=2.0,
        confirm_target=2,
        deadline=END + timedelta(days=1, hours=local_hour - 3),
    )


def _donor(area: str = "bole", past_donations: int = 1):
    donor, _ = make_donor(1, random.Random(1), CFG, [area], END - timedelta(days=100))
    return donor.model_copy(update={"past_donations": past_donations})


def test_probability_follows_the_documented_formula() -> None:
    traits = HiddenTraits(reliability=0.5, prefers_morning=True)
    near = _donor()
    assert show_up_probability(near, traits, _request(), AREAS, CFG) == pytest.approx(0.5 * 1.15)
    urgent = _request(Urgency.URGENT, local_hour=16)
    assert show_up_probability(near, traits, urgent, AREAS, CFG) == pytest.approx(
        0.5 * 1.15 * 1.2 * 0.7
    )
    new = _donor(past_donations=0)
    assert show_up_probability(new, traits, _request(), AREAS, CFG) == pytest.approx(0.5 * 0.8)
    far = _donor("akaky_kaliti")
    assert show_up_probability(far, traits, _request(), AREAS, CFG) < 0.5 * 1.15
    always = HiddenTraits(reliability=1.0, prefers_morning=True)
    assert show_up_probability(near, always, _request(Urgency.URGENT), AREAS, CFG) == 0.95


def test_donation_rate_matches_the_probability() -> None:
    """Saying yes more often than coming must not change the chance of coming."""
    rng = random.Random(3)
    draws = [simulate_contact(0.4, rng, CFG) for _ in range(20_000)]
    came = [d for d in draws if d.came]
    assert mean(d.came for d in draws) == pytest.approx(0.4, abs=0.015)
    assert mean(d.answer == Intent.YES for d in draws) == pytest.approx(0.52, abs=0.015)
    assert mean(d.deferred for d in came) == pytest.approx(CFG.deferral_prob, abs=0.03)
    assert all(d.answer == Intent.YES for d in came)
    assert not any(d.came and d.cancels for d in draws)


def test_same_seed_same_world() -> None:
    first = simulate_history(SETTINGS, 80, 15, seed=9, end=END)
    second = simulate_history(SETTINGS, 80, 15, seed=9, end=END)
    other = simulate_history(SETTINGS, 80, 15, seed=10, end=END)
    assert first == second
    assert first.contacts != other.contacts


def test_blood_type_shares(world) -> None:
    counts = Counter(d.blood_type for d in world.donors.values())
    for blood_type, share in CFG.blood_type_shares.items():
        assert counts[blood_type] / len(world.donors) == pytest.approx(share, abs=0.03)


def test_requests_are_finished_and_in_the_past(world) -> None:
    assert len(world.requests) == 250
    assert all(r.status == RequestStatus.COMPLETED for r in world.requests)
    assert all(r.deadline < END for r in world.requests)
    assert {to_local(r.deadline).hour for r in world.requests} == {11, 16}


def test_history_respects_the_real_rules(world) -> None:
    """Exact blood type, 7-day cooldown and 90 days between donations."""
    requests = {r.request_id: r for r in world.requests}
    sent = defaultdict(list)
    donated = defaultdict(list)
    for contact in world.contacts:
        request = requests[contact.request_id]
        assert world.donors[contact.donor_id].blood_type == request.blood_type
        assert contact.sent_at < request.deadline
        sent[contact.donor_id].append(contact.sent_at)
    for booking in world.bookings:
        assert booking.slot_time < requests[booking.request_id].deadline
        if booking.status == BookingStatus.DONATED:
            donated[booking.donor_id].append(local_date(booking.slot_time))
    for times in sent.values():
        times.sort()
        assert all(b - a >= timedelta(days=7) for a, b in zip(times, times[1:], strict=False))
    # A donor may be booked again only 90 days after a donation.
    for days in donated.values():
        days.sort()
        assert all((b - a).days >= 90 for a, b in zip(days, days[1:], strict=False))


def test_every_outcome_and_role_occurs(world) -> None:
    assert {b.status for b in world.bookings} == {
        BookingStatus.DONATED,
        BookingStatus.DEFERRED,
        BookingStatus.NO_SHOW,
        BookingStatus.CANCELLED,
    }
    assert {c.role for c in world.contacts} == set(ContactRole)
    came = [
        b for b in world.bookings if b.status in {BookingStatus.DONATED, BookingStatus.DEFERRED}
    ]
    deferred = mean(b.status == BookingStatus.DEFERRED for b in came)
    assert deferred == pytest.approx(CFG.deferral_prob, abs=0.03)


def test_no_leakage_features_match_an_independent_recalculation(world) -> None:
    """Recompute the history features of each contact from earlier contacts only."""
    booking_of = {(b.request_id, b.donor_id): b for b in world.bookings}
    requests = {r.request_id: r for r in world.requests}
    by_donor = defaultdict(list)
    for contact in world.contacts:
        by_donor[contact.donor_id].append(contact)
    for donor_id, contacts in by_donor.items():
        contacts.sort(key=lambda c: c.sent_at)
        for index, contact in enumerate(contacts):
            earlier = contacts[:index]
            answered = [c for c in earlier if c.intent != Intent.NONE]
            yes_rate = (
                sum(c.intent == Intent.YES for c in answered) / len(answered) if answered else 0.5
            )
            assert contact.features["past_yes_rate"] == pytest.approx(yes_rate, abs=1e-4)
            expected_days = (
                (contact.sent_at - earlier[-1].sent_at).total_seconds() / 86400
                if earlier
                else 365.0
            )
            assert contact.features["days_since_last_contact"] == pytest.approx(
                min(expected_days, 365), abs=0.01
            )
            donations = sum(
                1
                for c in earlier
                if (b := booking_of.get((c.request_id, donor_id)))
                and b.status == BookingStatus.DONATED
            )
            final = world.donors[donor_id].past_donations
            all_donations = sum(
                1
                for c in contacts
                if (b := booking_of.get((c.request_id, donor_id)))
                and b.status == BookingStatus.DONATED
            )
            assert contact.features["past_donations"] == final - all_donations + donations
            morning = to_local(requests[contact.request_id].deadline).hour < 12
            assert contact.features["is_morning"] == float(morning)


def test_hidden_traits_stay_out_of_records_and_scores(world, tmp_path) -> None:
    donor = next(iter(world.donors.values()))
    assert "reliability" not in donor.model_dump_json()
    assert "prefers_morning" not in donor.model_dump_json()
    assert not {"reliability", "prefers_morning"} & set(CSV_COLUMNS)
    for contact in world.contacts:
        expected = 1 / (1 + contact.features["distance_km"])
        assert contact.show_up_score == pytest.approx(expected, abs=1e-3)
        assert contact.model_version == "baseline"
    path = tmp_path / "traits.json"
    save_hidden_traits(world.traits, path)
    assert load_hidden_traits(path) == world.traits
    assert load_hidden_traits(tmp_path / "none.json") == {}


def test_training_rows_and_csv(deps, tmp_path) -> None:
    small = simulate_history(SETTINGS, 200, 40, seed=1, end=END)
    small.save(deps.repos)
    rows = build_training_rows(deps.repos)
    never_needed = [
        c for c in small.contacts if c.intent == Intent.YES and c.role == ContactRole.STANDBY
    ]
    assert never_needed, "the example must contain unused standby donors"
    assert len(rows) == len(small.contacts) - len(never_needed)
    donations = sum(b.status == BookingStatus.DONATED for b in small.bookings)
    assert sum(row["donated"] for row in rows) == donations
    assert [r["sent_at"] for r in rows] == sorted(r["sent_at"] for r in rows)

    path = tmp_path / "history.csv"
    assert export_history_csv(deps.repos, path) == len(rows)
    header = path.read_text(encoding="utf-8").splitlines()[0]
    assert header == (
        "request_id,donor_id,sent_at,distance_km,past_donations,past_yes_rate,"
        "past_no_show_rate,days_since_last_contact,is_urgent,is_morning,age,donated"
    )
    assert json.loads(small.requests[0].model_dump_json())["status"] == "Completed"


def test_first_contact_gets_the_prior() -> None:
    donor = _donor()
    features = showup_features(donor, _request(), END, DonorHistory(), AREAS)
    assert features["past_yes_rate"] == 0.5
