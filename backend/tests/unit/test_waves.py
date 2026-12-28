"""Wave size and the mix of proven and new donors."""

import random

import pytest

from app.domain.models import Contact
from app.recruitment_config import load_recruitment_config
from app.services.ranking import RankedDonor
from app.services.waves import choose_wave, effective_missing

CFG = load_recruitment_config()
PURE = CFG.model_copy(update={"exploration_share": 0.0, "exploration_share_urgent": 0.0})


def _ranked(scores: list[float], past_contacts: int = 9) -> list[RankedDonor]:
    from app.domain.models import Donor

    return [
        RankedDonor(
            donor=Donor(donor_id=f"tg-{i:03d}", telegram_chat_id=i),
            score=score,
            model_version="m",
            features={},
            reasons=[],
            past_contacts=past_contacts,
        )
        for i, score in enumerate(scores)
    ]


def _choose(ranked, missing, cfg=PURE, urgent=False, seed=1):
    return choose_wave(ranked, missing, cfg, urgent, random.Random(seed))


def test_worked_example_of_the_guide() -> None:
    scores = [0.82, 0.74, 0.69, 0.61, 0.55, 0.48, 0.40, 0.33]
    picks = _choose(_ranked(scores), 4)
    assert [p.ranked.score for p in picks] == scores[:7]
    assert {p.kind for p in picks} == {"exploit"}


@pytest.mark.parametrize(
    ("scores", "missing", "size"),
    [
        ([0.9] * 20, 1, 5),  # minimum
        ([0.1] * 100, 30, 40),  # maximum
        ([0.9] * 3, 1, 3),  # fewer candidates than the minimum
        ([0.9] * 20, 0, 0),
        ([0.9] * 20, -2.5, 0),
        ([], 4, 0),
    ],
)
def test_size_limits(scores, missing, size) -> None:
    assert len(_choose(_ranked(scores), missing)) == size


def test_explore_share_and_low_history() -> None:
    ranked = _ranked([0.5] * 30) + [
        r.model_copy(update={"donor": r.donor.model_copy(update={"donor_id": f"new-{i}"})})
        for i, r in enumerate(_ranked([0.2] * 30, past_contacts=1))
    ]
    picks = _choose(ranked, 8, cfg=CFG)
    exploit = [p for p in picks if p.kind == "exploit"]
    explore = [p for p in picks if p.kind == "explore"]
    assert len(exploit) == 13  # scores add up to 8 x 0.8 = 6.4
    assert len(explore) == round(13 * 0.2 / 0.8) == 3
    assert all(p.ranked.past_contacts <= CFG.explore_max_past_contacts for p in explore)
    assert len({p.ranked.donor.donor_id for p in picks}) == len(picks)
    urgent = _choose(ranked, 8, cfg=CFG, urgent=True)
    assert sum(p.kind == "explore" for p in urgent) == 2  # 15 x 0.1 / 0.9


def test_maximum_also_holds_with_exploration() -> None:
    picks = _choose(_ranked([0.05] * 200, past_contacts=0), 30, cfg=CFG)
    assert len(picks) == 40
    assert sum(p.kind == "explore" for p in picks) == 8


def test_no_new_donors_means_all_exploit() -> None:
    picks = _choose(_ranked([0.9] * 30), 2, cfg=CFG)
    assert {p.kind for p in picks} == {"exploit"}
    assert len(picks) == 5


def test_same_seed_same_wave() -> None:
    ranked = _ranked([0.3] * 50, past_contacts=0)
    assert _choose(ranked, 5, cfg=CFG, seed=4) == _choose(ranked, 5, cfg=CFG, seed=4)


def test_effective_missing(clock) -> None:
    pending = [
        Contact(
            request_id="r-1",
            donor_id=f"tg-{i}",
            wave_number=1,
            wave_slot_kind="exploit",
            sent_at=clock.now(),
            show_up_score=0.5,
            model_version="m",
        )
        for i in range(2)
    ]
    assert effective_missing(8, 3, pending, subtract_pending=True) == 4.0
    assert effective_missing(8, 3, pending, subtract_pending=False) == 5.0
