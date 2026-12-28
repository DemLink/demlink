"""The decision log: every automatic decision with its facts and explanation."""

import logging

from app.deps import Deps
from app.domain.enums import AgentStep
from app.domain.models import AgentDecision, BloodRequest
from app.services.explanations import explain

logger = logging.getLogger(__name__)


def log_decision(
    req: BloodRequest,
    step: AgentStep,
    action: str,
    reason: str,
    deps: Deps,
    facts: dict | None = None,
    explain_as: str | None = None,
) -> AgentDecision:
    """Store what was decided and why, for the decision log on the dashboard."""
    facts = {"blood_type": req.blood_type.value, "target": req.confirm_target, **(facts or {})}
    llm = deps.llm if deps.config.llm_explain else None
    decision = AgentDecision(
        request_id=req.request_id,
        decided_at=deps.clock.now(),
        step=step,
        action=action,
        facts=facts,
        reason=reason,
        explanation=explain(explain_as or action, facts, llm),
    )
    deps.repos.decisions.add(decision)
    logger.info("Agent request_id=%s step=%s action=%s", req.request_id, step.value, action)
    return decision
