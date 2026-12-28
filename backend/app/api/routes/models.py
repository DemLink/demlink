"""Model quality for staff, and retraining in demo mode."""

from fastapi import APIRouter

from app.api.deps import BankStaff, DepsParam
from app.api.schemas import ModelMetrics, Started
from app.domain.errors import Forbidden
from app.services.model_metrics import model_metrics

router = APIRouter(prefix="/model", tags=["model"])


@router.get("/metrics")
def metrics(user: BankStaff, deps: DepsParam) -> ModelMetrics:
    return ModelMetrics.model_validate(model_metrics(deps))


@router.post("/retrain", status_code=202)
def retrain(user: BankStaff, deps: DepsParam) -> Started:
    """Run the weekly learning job now. Only for demonstrations."""
    if not deps.config.demo_mode:
        raise Forbidden("Retraining by hand is only possible in demo mode")
    deps.learning_trigger.start()
    return Started()
