"""Policy evaluation and reply classifier evaluation."""

import json

import pytest

pytest.importorskip("sklearn", reason="needs learning/requirements.txt")

from app.adapters.local.fake_llm import FakeLLM
from learning.eval_classifier import INTENTS, load_replies
from learning.eval_classifier import evaluate as evaluate_replies
from learning.evaluate import EvaluationSettings, evaluate_policy, summarise
from learning.evaluation_report import write_report

SMALL = EvaluationSettings(requests=2, seed=3, donors=250, history=60)


def test_same_seed_same_numbers() -> None:
    first = evaluate_policy("model_mixed", SMALL)
    assert first == evaluate_policy("model_mixed", SMALL)
    assert [row["request"] for row in first["rows"]] == [1, 2]


def test_metrics() -> None:
    base = {
        "units_needed": 4,
        "escalated": False,
        "exploit_messages": 10,
        "exploit_donations": 4,
        "explore_messages": 0,
        "explore_donations": 0,
    }
    rows = [
        {**base, "messages": 10, "donations": 4, "filled": True, "minutes_to_booked": 30.0},
        {**base, "messages": 10, "donations": 1, "filled": False, "minutes_to_booked": None},
    ]
    metrics = summarise(rows)
    assert metrics["donors_per_10_messages"] == 2.5
    assert metrics["messages_per_donation"] == 4.0
    assert (metrics["fill_rate"], metrics["booked_rate"]) == (0.5, 0.5)
    assert metrics["mean_minutes_to_fill"] == 30.0
    assert metrics["explore_donation_rate"] is None


def test_report_shows_a_failed_policy(tmp_path) -> None:
    good = evaluate_policy("baseline", SMALL)
    text = write_report({"baseline": good, "model": {"error": "boom"}}, SMALL, tmp_path)
    assert "model failed: boom" in text
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["data_source"] == "simulated"
    assert (tmp_path / "comparison.png").stat().st_size > 10_000
    assert len((tmp_path / "requests.csv").read_text(encoding="utf-8").splitlines()) == 3


def test_reply_fixture_and_keyword_rules() -> None:
    replies = load_replies()
    assert len(replies) >= 40
    assert {r["intent"] for r in replies} == set(INTENTS)
    result = evaluate_replies(FakeLLM(), replies)
    assert 0.5 < result["accuracy"] <= 1
    # The rules may miss a meaning, but they must not turn a refusal into a yes.
    assert result["confusion"]["no", "yes"] == 0
    assert result["confusion"]["yes", "no"] == 0
