"""One clear sentence for staff about each agent decision.

Templates always work. With ``LLM_EXPLAIN=true`` the language model may
rephrase the sentence, but it cannot add numbers that are not already there.
"""

import logging
import re
from collections import defaultdict

from app.domain.errors import LLMError
from app.ports.llm import LLMClient

logger = logging.getLogger(__name__)

MAX_LENGTH = 200

_TEMPLATES = {
    "propose": (
        "Proposed {size} {blood_type} donors for the first wave. "
        "Nothing is sent until staff approve."
    ),
    "send_wave": (
        "Invited {sent} {blood_type} donors in wave {wave_number} because {missing} "
        "of {target} confirmations are still missing."
    ),
    "wait": "Waiting for {pending} open replies before inviting more donors.",
    "escalate": (
        "Only {confirmed} of {target} donors confirmed and less than {hours} hours are left. "
        "Please help to find donors."
    ),
    "widen_area": "No more donors nearby, so the search area grows to {radius_km} km.",
    "book": "{confirmed} of {target} donors confirmed. The request is fully booked.",
    "promote_standby": "A donor cancelled, so a standby donor took the place.",
    "reopen": (
        "A donor cancelled and nobody is on standby. Looking for donors again, "
        "{confirmed} of {target} are confirmed."
    ),
    "reconfirm": "Asked {asked} booked donors if they are still coming.",
    "unreconfirmed": "{waiting} booked donors did not confirm again. Please call them.",
    "no_candidates": (
        "No more eligible {blood_type} donors to invite. {confirmed} of {target} are confirmed."
    ),
    "no_slots": "No donation time is left before the deadline, so no more donors are invited.",
    "deadline_passed": (
        "The deadline has passed with {confirmed} of {target} confirmations. "
        "Please record the outcomes and close the request."
    ),
    "error": "The agent had a technical problem and will try again.",
    "stopped": "The agent stopped after repeated technical problems. Please handle this request.",
}

_SYSTEM_PROMPT = (
    "Rewrite the sentence in simple English for blood bank staff. Use one sentence of at most "
    "200 characters. Keep every number exactly as it is and add no new facts. "
    "Return only the sentence."
)
_SINGULAR = re.compile(r"\b(1 (?:\S+ )?)(donor|hour)s\b|\b(1 open )replies\b")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def explain(action: str, facts: dict, llm: LLMClient | None = None) -> str:
    """Describe a decision. ``llm`` is optional and never decides anything."""
    values = defaultdict(lambda: "?", {key: _short(value) for key, value in facts.items()})
    sentence = _use_singular(_TEMPLATES[action].format_map(values))
    if llm is None:
        return sentence
    try:
        rephrased = llm.complete_json(_SYSTEM_PROMPT, sentence, max_tokens=100).strip()
    except LLMError:
        logger.warning("Language model unavailable, using the template")
        return sentence
    return rephrased if _is_faithful(rephrased, sentence) else sentence


def _is_faithful(text: str, original: str) -> bool:
    """Accept only a short single line with exactly the numbers of the original."""
    return (
        0 < len(text) <= MAX_LENGTH
        and "\n" not in text
        and sorted(_NUMBER.findall(text)) == sorted(_NUMBER.findall(original))
    )


def _use_singular(sentence: str) -> str:
    """Write "1 donor" instead of "1 donors"."""
    return _SINGULAR.sub(lambda m: f"{m[3]}reply" if m[3] else m[1] + m[2], sentence)


def _short(value: object) -> object:
    """Show 4.0 as 4 and 4.27 as 4.3."""
    return f"{value:.1f}".removesuffix(".0") if isinstance(value, float) else value
