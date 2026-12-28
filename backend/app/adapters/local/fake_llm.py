"""Language model stand-in that needs no network."""

import json
import re
from collections.abc import Iterable

from app.domain.errors import LLMError
from app.services.interpretation import interpret_keywords

_REPLY = re.compile(r"<reply>(.*?)</reply>", re.DOTALL)


class FakeLLM:
    """Answers with keyword rules, or with prepared answers in tests.

    ``scripted`` answers are returned in order. An exception in the list is
    raised as an ``LLMError``, like a real provider failure.
    """

    def __init__(self, scripted: Iterable[str | Exception] | None = None) -> None:
        self._scripted = None if scripted is None else list(scripted)
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str, max_tokens: int = 200) -> str:
        self.calls.append((system, user))
        if self._scripted is None:
            return self._keyword_answer(user)
        if not self._scripted:
            raise LLMError("no scripted answer left")
        answer = self._scripted.pop(0)
        if isinstance(answer, Exception):
            raise LLMError(str(answer)) from answer
        return answer

    @staticmethod
    def _keyword_answer(user: str) -> str:
        match = _REPLY.search(user)
        result = interpret_keywords(match.group(1) if match else "")
        return json.dumps(
            {
                "intent": result.intent,
                "preferred_time": None,
                "time_qualifier": None,
                "language": "unknown",
                "confidence": 0.3 if result.intent == "unclear" else result.confidence,
            }
        )
