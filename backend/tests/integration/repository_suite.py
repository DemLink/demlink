"""Shared repository contract test suite.

Every store adapter (SQLite in S02, DynamoDB in S17) must pass these checks
using a factory returning a fresh ``Repositories`` bundle.
"""

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone

import pytest

from app.domain.enums import (
    AgentStep,
    BloodType,
    BookingStatus,
    RecommendationMethod,
    RequestStatus,
    Urgency,
    WaveSlotKind,
)
from app.domain.errors import VersionConflict
from app.domain.models import (
    AgentDecision,
    BloodRequest,
    Booking,
    Campaign,
    CampaignRecommendation,
    Contact,
    DemandForecast,
    Donor,
)
from app.ports.repositories import Repositories

T0 = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 12, 23, 11, 0, tzinfo=timezone.utc)
DEADLINE = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)


def run_repository_suite(make_repos: Callable[[], Repositories]) -> None:
    """Execute all contract assertions against a fresh repository bundle."""
    _test_donor_round_trip_and_filters(make_repos())
    _test_request_versioning(make_repos())
    _test_contacts_queries(make_repos())
    _test_bookings_conditional_create(make_repos())
    _test_decisions_order(make_repos())
    _test_processed_updates(make_repos())
    _test_recommendations_campaigns_forecasts(make_repos())
    _test_mixed_utc_offsets_sort_by_time(make_repos())
    _test_updates_and_listing(make_repos())


def _make_request(
    request_id: str, status: RequestStatus = RequestStatus.RECRUITING
) -> BloodRequest:
    return BloodRequest(
        request_id=request_id,
        requester="alice",
        centre_id="bole_centre",
        blood_type=BloodType.O_NEG,
        units_needed=2,
        urgency=Urgency.URGENT,
        buffer_factor=2.0,
        confirm_target=4,
        deadline=DEADLINE,
        status=status,
    )


def _test_donor_round_trip_and_filters(repos: Repositories) -> None:
    d1 = Donor(donor_id="tg-77", telegram_chat_id=77, opted_in=True, blood_type=BloodType.O_NEG)
    d2 = Donor(donor_id="tg-88", telegram_chat_id=88, opted_in=True, blood_type=BloodType.A_POS)
    d3 = Donor(donor_id="tg-99", telegram_chat_id=99, opted_in=False, blood_type=BloodType.O_NEG)
    repos.donors.put(d1)
    repos.donors.put(d2)
    repos.donors.put(d3)

    assert repos.donors.get("tg-77") == d1
    assert repos.donors.get_by_chat(77) == d1
    assert repos.donors.get("missing") is None
    assert len(repos.donors.list_all()) == 3
    assert {d.donor_id for d in repos.donors.list_opted_in()} == {"tg-77", "tg-88"}
    assert {d.donor_id for d in repos.donors.list_opted_in({"O-"})} == {"tg-77"}


def _test_request_versioning(repos: Repositories) -> None:
    req = _make_request("r-1")
    repos.requests.create(req)
    saved = repos.requests.get("r-1")
    assert saved is not None
    assert saved.version == 0

    updated = repos.requests.update(
        saved.model_copy(update={"current_wave": 1}), expected_version=0
    )
    assert updated.version == 1
    assert updated.current_wave == 1

    with pytest.raises(VersionConflict):
        repos.requests.update(saved.model_copy(update={"current_wave": 2}), expected_version=0)


def _test_contacts_queries(repos: Repositories) -> None:
    repos.requests.create(_make_request("r-open", RequestStatus.RECRUITING))
    repos.requests.create(_make_request("r-done", RequestStatus.COMPLETED))

    c_open = Contact(
        request_id="r-open",
        donor_id="tg-1",
        wave_number=1,
        wave_slot_kind=WaveSlotKind.EXPLOIT,
        sent_at=T0,
        show_up_score=0.8,
        model_version="baseline",
        needs_staff_review=True,
    )
    c_done = Contact(
        request_id="r-done",
        donor_id="tg-1",
        wave_number=1,
        wave_slot_kind=WaveSlotKind.EXPLORE,
        sent_at=T1,
        show_up_score=0.6,
        model_version="baseline",
    )

    assert repos.contacts.create(c_open) is True
    assert repos.contacts.create(c_open) is False
    assert repos.contacts.create(c_done) is True

    assert [c.request_id for c in repos.contacts.open_for_donor("tg-1")] == ["r-open"]
    assert [c.request_id for c in repos.contacts.needing_review()] == ["r-open"]
    assert [c.request_id for c in repos.contacts.all_finished()] == ["r-done"]


def _test_bookings_conditional_create(repos: Repositories) -> None:
    b = Booking(
        booking_id="b-r-1-tg-1",
        donor_id="tg-1",
        request_id="r-1",
        slot_time=T0,
        status=BookingStatus.BOOKED,
    )
    assert repos.bookings.create(b) is True
    assert repos.bookings.create(b) is False
    assert repos.bookings.get(b.booking_id) == b
    assert len(repos.bookings.for_request("r-1")) == 1
    assert len(repos.bookings.all()) == 1


def _test_decisions_order(repos: Repositories) -> None:
    for ts, action in ((T2, "third"), (T0, "first"), (T1, "second")):
        repos.decisions.add(
            AgentDecision(
                request_id="r-1",
                decided_at=ts,
                step=AgentStep.CHECK,
                action=action,
                reason="test",
                explanation="test",
            )
        )
    assert [d.action for d in repos.decisions.for_request("r-1")] == ["first", "second", "third"]


def _test_processed_updates(repos: Repositories) -> None:
    assert repos.processed_updates.mark_if_new(5) is True
    assert repos.processed_updates.mark_if_new(5) is False
    assert repos.processed_updates.mark_if_new(6) is True


def _test_recommendations_campaigns_forecasts(repos: Repositories) -> None:
    rec = CampaignRecommendation(
        rec_id="c-2027-W02-O--bole",
        week="2027-W02",
        blood_type=BloodType.O_NEG,
        area_id="bole",
        suggested_date=date(2027, 1, 9),
        suggested_time="09:00",
        donors_registered=10,
        expected_donors=4.5,
        rule_score=0.75,
        method=RecommendationMethod.RULE,
        reason="test",
    )
    repos.recommendations.put(rec)
    assert repos.recommendations.get(rec.rec_id) == rec
    assert len(repos.recommendations.list(week="2027-W02")) == 1

    camp = Campaign(
        campaign_id="camp-1",
        area_id="bole",
        date=date(2026, 12, 1),
        slot="morning",
        target_blood_types=[BloodType.O_NEG],
        donations=8,
        source="simulated",
    )
    repos.campaigns.add(camp)
    assert repos.campaigns.all() == [camp]

    fc = DemandForecast(
        blood_type=BloodType.O_NEG,
        week="2027-W02",
        centre_id="bole_centre",
        predicted_units=6.0,
        model_version="ma4",
    )
    repos.forecasts.put(fc)
    assert repos.forecasts.list(blood_type="O-") == [fc]
    # Another centre in the same week is a separate forecast.
    repos.forecasts.put(fc.model_copy(update={"centre_id": "other_centre"}))
    assert len(repos.forecasts.list(blood_type="O-")) == 2
    repos.forecasts.put(fc.model_copy(update={"actual_units": 4}))
    assert len(repos.forecasts.list()) == 2

    repos.recommendations.delete(rec.rec_id)
    assert repos.recommendations.get(rec.rec_id) is None


def _test_mixed_utc_offsets_sort_by_time(repos: Repositories) -> None:
    addis = timezone(timedelta(hours=3))
    early = datetime(2026, 12, 23, 11, 30, tzinfo=addis)  # 08:30 UTC, before T0
    for moment, action in ((T0, "second"), (early, "first")):
        repos.decisions.add(
            AgentDecision(
                request_id="r-1",
                decided_at=moment,
                step=AgentStep.CHECK,
                action=action,
                reason="test",
                explanation="test",
            )
        )
    assert [d.action for d in repos.decisions.for_request("r-1")] == ["first", "second"]


def _test_updates_and_listing(repos: Repositories) -> None:
    for number, created in ((1, T0), (2, T2), (3, T1)):
        request = _make_request(f"r-{number}").model_copy(update={"created_at": created})
        repos.requests.create(request)
    assert [r.request_id for r in repos.requests.list()] == ["r-2", "r-3", "r-1"]
    assert [r.request_id for r in repos.requests.list(limit=1)] == ["r-2"]
    assert repos.requests.list(statuses={"Completed"}) == []

    first = repos.requests.get("r-1")
    repos.requests.update(first.model_copy(update={"status": RequestStatus.COMPLETED}), 0)
    assert [r.request_id for r in repos.requests.list(statuses={"Completed"})] == ["r-1"]

    booking = Booking(booking_id="b-r-1-tg-1", donor_id="tg-1", request_id="r-1", slot_time=T0)
    repos.bookings.put(booking)
    repos.bookings.put(booking.model_copy(update={"status": BookingStatus.DONATED}))
    assert [b.status for b in repos.bookings.all()] == [BookingStatus.DONATED]

    contact = Contact(
        request_id="r-2",
        donor_id="tg-1",
        wave_number=1,
        wave_slot_kind=WaveSlotKind.EXPLOIT,
        sent_at=T0,
        show_up_score=0.5,
        model_version="baseline",
        needs_staff_review=True,
    )
    repos.contacts.create(contact)
    repos.contacts.put(contact.model_copy(update={"needs_staff_review": False}))
    assert repos.contacts.needing_review() == []
    assert len(repos.contacts.for_request("r-2")) == 1
