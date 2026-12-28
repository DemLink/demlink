"""Measures how well typed replies are understood.

    python -m learning.eval_classifier --provider fake
    python -m learning.eval_classifier --provider bedrock   # needs AWS access

``fake`` measures the keyword rules, which are the fallback. The 85% target in
docs/09-testing-strategy.md is for the language model.
"""

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from app.adapters.local.fake_llm import FakeLLM
from app.config import load_settings
from app.domain.errors import DomainError
from app.ports.llm import LLMClient
from app.services.interpretation import InterpretationContext, interpret

INTENTS = ("yes", "no", "later", "unclear")
FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "typed_replies.jsonl"
_CONTEXT = InterpretationContext(request_blood_type="O-", request_date=date(2027, 1, 5))


def load_replies(path: Path = FIXTURE) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def evaluate(llm: LLMClient, replies: list[dict]) -> dict:
    """Accuracy, accuracy per language, and the count of (expected, answered)."""
    pairs = [(r["intent"], interpret(r["text"], _CONTEXT, llm).intent) for r in replies]
    languages = {}
    for language in sorted({r["language"] for r in replies}):
        right = [
            e == a for r, (e, a) in zip(replies, pairs, strict=True) if r["language"] == language
        ]
        languages[language] = round(sum(right) / len(right), 3)
    return {
        "accuracy": round(sum(e == a for e, a in pairs) / len(pairs), 3),
        "by_language": languages,
        "confusion": Counter(pairs),
        # The harmful mistakes: yes and no mixed up. "Unclear" only costs staff time.
        "wrong_yes_or_no": [
            r["text"]
            for r, (e, a) in zip(replies, pairs, strict=True)
            if a in ("yes", "no") and a != e
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m learning.eval_classifier")
    parser.add_argument("--provider", choices=["fake", "bedrock"], default="fake")
    args = parser.parse_args(argv)
    try:
        llm: LLMClient = FakeLLM()
        if args.provider == "bedrock":
            from app.adapters.aws.bedrock_llm import BedrockLLM

            llm = BedrockLLM.from_settings(load_settings())
    except DomainError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    replies = load_replies()
    result = evaluate(llm, replies)
    print(f"Provider {args.provider}, {len(replies)} replies")
    print(f"Accuracy: {result['accuracy']:.0%}")
    print("By language:", ", ".join(f"{k} {v:.0%}" for k, v in result["by_language"].items()))
    print(f"\n{'expected':<10}" + "".join(f"{name:>9}" for name in INTENTS))
    for expected in INTENTS:
        cells = "".join(f"{result['confusion'][expected, a]:>9}" for a in INTENTS)
        print(f"{expected:<10}{cells}")
    print("\nWrong yes or no:", result["wrong_yes_or_no"] or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
