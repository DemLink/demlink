"""Local data store: one SQLite file behind all repository ports (ADR-017)."""

from app.adapters.local.sqlite_database import SqliteDatabase
from app.adapters.local.sqlite_planning import (
    SqliteCampaignHistoryRepository,
    SqliteCampaignRecommendationRepository,
    SqliteForecastRepository,
)
from app.adapters.local.sqlite_recruitment import (
    SqliteBookingRepository,
    SqliteContactRepository,
    SqliteDecisionRepository,
    SqliteDonorRepository,
    SqliteProcessedUpdateRepository,
    SqliteRequestRepository,
)
from app.ports.clock import Clock
from app.ports.repositories import Repositories


class SqliteStore:
    """Owns the database connection and the repositories built on it."""

    def __init__(self, db_path: str, clock: Clock) -> None:
        self.database = SqliteDatabase(db_path)
        self.repositories = Repositories(
            donors=SqliteDonorRepository(self.database),
            requests=SqliteRequestRepository(self.database, clock),
            contacts=SqliteContactRepository(self.database),
            bookings=SqliteBookingRepository(self.database),
            decisions=SqliteDecisionRepository(self.database),
            processed_updates=SqliteProcessedUpdateRepository(self.database, clock),
            recommendations=SqliteCampaignRecommendationRepository(self.database),
            campaigns=SqliteCampaignHistoryRepository(self.database),
            forecasts=SqliteForecastRepository(self.database),
        )

    def create_schema(self) -> None:
        """Create all tables and indexes. Safe to call repeatedly."""
        self.database.create_schema()

    def close(self) -> None:
        self.database.close()
