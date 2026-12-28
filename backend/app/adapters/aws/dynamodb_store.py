"""Data store on AWS: one DynamoDB table per repository (docs/04-database.md section 7)."""

from app.adapters.aws.clients import resource
from app.adapters.aws.dynamodb_planning import (
    DynamoCampaignHistoryRepository,
    DynamoCampaignRecommendationRepository,
    DynamoForecastRepository,
)
from app.adapters.aws.dynamodb_recruitment import (
    DynamoBookingRepository,
    DynamoContactRepository,
    DynamoDecisionRepository,
    DynamoDonorRepository,
    DynamoProcessedUpdateRepository,
    DynamoRequestRepository,
)
from app.adapters.aws.dynamodb_table import DynamoTable
from app.config import Settings
from app.ports.clock import Clock
from app.ports.repositories import Repositories


def build_dynamodb_repositories(settings: Settings, clock: Clock) -> Repositories:
    """Repositories on the tables ``<TABLE_PREFIX><name>``, made by ``template.yaml``."""
    # The tables are small, so short bursts are throttled. boto3 waits and tries again.
    dynamodb = resource("dynamodb", settings, retries={"mode": "standard", "max_attempts": 10})

    def table(name: str) -> DynamoTable:
        return DynamoTable(dynamodb, f"{settings.table_prefix}{name}")

    requests = DynamoRequestRepository(table("requests"), clock)
    return Repositories(
        donors=DynamoDonorRepository(table("donors")),
        requests=requests,
        contacts=DynamoContactRepository(table("contacts"), requests),
        bookings=DynamoBookingRepository(table("bookings")),
        decisions=DynamoDecisionRepository(table("agent-decisions")),
        processed_updates=DynamoProcessedUpdateRepository(table("processed-updates"), clock),
        recommendations=DynamoCampaignRecommendationRepository(table("campaign-recommendations")),
        campaigns=DynamoCampaignHistoryRepository(table("campaigns")),
        forecasts=DynamoForecastRepository(table("demand-forecasts")),
    )
