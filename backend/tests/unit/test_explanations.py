"""Explanations are always one sentence, and never contain invented numbers."""

import pytest

from app.domain.errors import LLMError
from app.services.explanations import _TEMPLATES, explain
from tests.fakes import FakeLLM

FACTS = {"sent": 9, "blood_type": "O-", "wave_number": 2, "missing": 5, "target": 8}


def test_template() -> None:
    assert explain("send_wave", FACTS) == (
        "Invited 9 O- donors in wave 2 because 5 of 8 confirmations are still missing."
    )


def test_singular() -> None:
    assert "1 O- donor in wave" in explain("send_wave", {**FACTS, "sent": 1})
    assert explain("wait", {"pending": 1}).startswith("Waiting for 1 open reply before")
    assert "11 O- donors" in explain("send_wave", {**FACTS, "sent": 11})


@pytest.mark.parametrize("action", _TEMPLATES)
def test_every_template_survives_missing_facts(action) -> None:
    assert explain(action, {})


def test_faithful_rephrasing_is_used() -> None:
    text = "Wave 2 went to 9 O- donors, as 5 of 8 confirmations are missing."
    assert explain("send_wave", FACTS, FakeLLM([text])) == text


@pytest.mark.parametrize(
    "answer",
    [
        "Wave 2 went to 10 donors, as 5 of 8 confirmations are missing.",
        "We invited more donors.",
        "",
        "2 9 5 8 " + "x" * 200,
        "Wave 2: 9 donors.\nMissing 5 of 8.",
        LLMError("down"),
    ],
)
def test_other_answers_are_replaced_by_the_template(answer) -> None:
    assert explain("send_wave", FACTS, FakeLLM([answer])) == explain("send_wave", FACTS)
