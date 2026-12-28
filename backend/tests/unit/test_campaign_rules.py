"""Rule-based campaign score, checked against the worked example in S12."""

import pytest
import yaml

from app.campaign_config import DEFAULT_CAMPAIGN_RULES_PATH, FACTORS, load_campaign_rules
from app.domain.errors import ConfigError
from app.services.campaign_scoring import AreaCandidate, rule_scores

CFG = load_campaign_rules()


def _area(area_id: str, *values: float) -> AreaCandidate:
    return AreaCandidate(area_id, dict(zip(FACTORS, values, strict=True)))


def test_worked_example() -> None:
    scored = rule_scores(
        [
            _area("C", 10, 0.20, 0.70, 60, 0.70),
            _area("A", 40, 0.30, 0.60, 90, 0.80),
            _area("B", 20, 0.40, 0.50, 30, 0.90),
        ],
        CFG,
    )
    assert [s.area_id for s in scored] == ["A", "B", "C"]
    assert [round(s.score, 3) for s in scored] == [0.750, 0.467, 0.225]
    supply = scored[0].factors["donor_supply"]
    assert supply == {"value": 40, "normalized": 1.0, "weight": 0.35, "contribution": 0.35}
    assert scored[0].top_factors() == ["donor_supply", "campaign_recency"]
    assert scored[1].top_factors() == ["past_turnout_rate", "donor_supply"]


def test_equal_values_count_half() -> None:
    scored = rule_scores([_area("a", *[1] * 5), _area("b", *[1] * 5)], CFG)
    assert [s.score for s in scored] == [0.5, 0.5]
    assert all(f["normalized"] == 0.5 for f in scored[0].factors.values())
    assert rule_scores([_area("a", 9, 9, 9, 9, 9)], CFG)[0].score == 0.5
    assert rule_scores([], CFG) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"weights": {**CFG.weights, "donor_supply": 0.5}},
        {"weights": {"donor_supply": 1.0}},
        {"weights": {**CFG.weights, "donor_supply": -0.35, "engagement": 0.85}},
        {"default_time": "10:00"},
        {"default_day": "someday"},
        {"top_n": 0},
        {"slots": {"morning": "09:00"}},
        {"extra": 1},
    ],
)
def test_wrong_config_stops_the_start(tmp_path, changes) -> None:
    data = yaml.safe_load(DEFAULT_CAMPAIGN_RULES_PATH.read_text(encoding="utf-8"))
    path = tmp_path / "campaign_rules.yaml"
    path.write_text(yaml.safe_dump({**data, **changes}), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_campaign_rules(path)
