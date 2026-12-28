"""Sending one wave with stored donors."""

import pytest

from app.agent.tools import find_potential_donors, rank_donors, send_wave
from app.domain.enums import DeliveryStatus, RequestStatus
from app.domain.errors import InvalidState
from app.ml.features import FEATURE_NAMES
from app.services.waves import WavePick
from tests.helpers import RID, add_donor, add_request, contact_of


def _picks(deps, request, explore=()):
    ranked = rank_donors(find_potential_donors(request, deps), request, deps)
    return [
        WavePick(ranked=r, kind="explore" if r.donor.donor_id in explore else "exploit")
        for r in ranked
    ]


def test_wave_is_stored_and_sent(deps, messenger) -> None:
    request = add_request(deps)
    for chat_id in (1, 2, 3):
        add_donor(deps, chat_id)
    result = send_wave(request, _picks(deps, request, explore={"tg-3"}), deps)
    assert (result.sent, result.failed, result.skipped) == (3, 0, 0)
    assert (result.exploit, result.explore, result.expected) == (2, 1, 3.0)

    contact = contact_of(deps, 3)
    assert contact.wave_slot_kind == "explore"
    assert contact.model_version == "baseline"
    assert tuple(contact.features) == FEATURE_NAMES
    assert contact.show_up_score == 1.0
    assert deps.repos.requests.get(RID).current_wave == 1
    assert deps.repos.donors.get("tg-3").last_contacted_at == deps.clock.now()
    assert messenger.last_buttons(3) == [f"ans:yes:{RID}", f"ans:no:{RID}"]
    assert "O- blood is needed at Bole Centre (demo) by Wed 23 Dec, 16:00" in messenger.last_text(3)


def test_second_call_sends_nothing(deps, messenger) -> None:
    request = add_request(deps)
    add_donor(deps, 1)
    picks = _picks(deps, request)
    send_wave(request, picks, deps)
    again = send_wave(deps.repos.requests.get(RID), picks, deps)
    assert (again.sent, again.skipped) == (0, 1)
    assert len(messenger.sent) == 1
    assert deps.repos.requests.get(RID).current_wave == 1


def test_stop_after_ranking_is_respected(deps, messenger, donor_chat) -> None:
    request = add_request(deps)
    add_donor(deps, 1)
    picks = _picks(deps, request)
    donor_chat(1).text("STOP")
    sent_before = len(messenger.sent)
    assert send_wave(request, picks, deps).skipped == 1
    assert len(messenger.sent) == sent_before
    assert contact_of(deps, 1) is None


def test_blocked_and_failed_messages(deps, messenger) -> None:
    request = add_request(deps)
    for chat_id in (1, 2, 3):
        add_donor(deps, chat_id)
    messenger.blocked_for = {1}
    messenger.fail_for = {2}
    result = send_wave(request, _picks(deps, request), deps)
    assert (result.sent, result.failed) == (1, 2)
    assert contact_of(deps, 1).delivery_status == DeliveryStatus.FAILED
    assert deps.repos.donors.get("tg-1").reachable is False
    assert deps.repos.donors.get("tg-2").reachable is True
    assert deps.repos.donors.get("tg-2").last_contacted_at is None


@pytest.mark.parametrize("status", ["AwaitingApproval", "Booked", "Completed", "Cancelled"])
def test_no_invitations_in_other_states(deps, messenger, status) -> None:
    request = add_request(deps, status=RequestStatus(status))
    add_donor(deps, 1)
    with pytest.raises(InvalidState):
        send_wave(request, _picks(deps, request), deps)
    assert messenger.sent == []
