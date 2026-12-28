"""Ordering of candidates."""

from app.domain.models import Donor
from app.services.ranking import RankContext, rank_donors
from tests.helpers import add_donor, add_request


def test_nearest_first_without_model_and_stable_order(deps) -> None:
    request = add_request(deps)
    donors = [
        add_donor(deps, 3, area_id="yeka"),
        add_donor(deps, 2),
        add_donor(deps, 1),
        add_donor(deps, 4, area_id="akaky_kaliti"),
    ]
    context = RankContext.load(deps)
    ranked = rank_donors(donors, request, context)
    assert [r.donor.donor_id for r in ranked] == ["tg-1", "tg-2", "tg-3", "tg-4"]
    assert ranked == rank_donors(list(reversed(donors)), request, context)
    assert {r.model_version for r in ranked} == {"baseline"}


def test_donor_with_unknown_area_is_skipped(deps, caplog) -> None:
    request = add_request(deps)
    lost: Donor = add_donor(deps, 1, area_id="atlantis")
    assert rank_donors([lost], request, RankContext.load(deps)) == []
    assert "tg-1" in caplog.text


def test_no_candidates(deps) -> None:
    assert rank_donors([], add_request(deps), RankContext.load(deps)) == []
