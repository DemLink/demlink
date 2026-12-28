"""SQLite repositories for campaign recommendations, campaigns and forecasts."""

from app.adapters.local.sqlite_database import SqliteDatabase, dump_model, load_model
from app.domain.models import Campaign, CampaignRecommendation, DemandForecast


class SqliteCampaignRecommendationRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def put(self, rec: CampaignRecommendation) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO campaign_recommendations (rec_id, week, status, doc)"
            " VALUES (?, ?, ?, ?)",
            (rec.rec_id, rec.week, rec.status.value, dump_model(rec)),
        )

    def get(self, rec_id: str) -> CampaignRecommendation | None:
        found = self._select("WHERE rec_id = ?", [rec_id])
        return found[0] if found else None

    def delete(self, rec_id: str) -> None:
        self._db.execute("DELETE FROM campaign_recommendations WHERE rec_id = ?", (rec_id,))

    def _select(self, where: str, params: list[str]) -> list[CampaignRecommendation]:
        rows = self._db.query(
            f"SELECT rec_id, doc FROM campaign_recommendations {where} ORDER BY rec_id", params
        )
        return [
            load_model(CampaignRecommendation, doc, "campaign_recommendations", key)
            for key, doc in rows
        ]

    def list(
        self, week: str | None = None, status: str | None = None
    ) -> list[CampaignRecommendation]:
        filters = {"week": week, "status": status}
        used = {column: value for column, value in filters.items() if value is not None}
        where = "WHERE " + " AND ".join(f"{column} = ?" for column in used) if used else ""
        return self._select(where, list(used.values()))


class SqliteCampaignHistoryRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def add(self, campaign: Campaign) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO campaigns (campaign_id, date, doc) VALUES (?, ?, ?)",
            (campaign.campaign_id, campaign.date.isoformat(), dump_model(campaign)),
        )

    def all(self) -> list[Campaign]:
        rows = self._db.query("SELECT campaign_id, doc FROM campaigns ORDER BY date, campaign_id")
        return [load_model(Campaign, doc, "campaigns", key) for key, doc in rows]


class SqliteForecastRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def put(self, f: DemandForecast) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO demand_forecasts (blood_type, week, centre_id, doc)"
            " VALUES (?, ?, ?, ?)",
            (f.blood_type.value, f.week, f.centre_id, dump_model(f)),
        )

    def list(self, blood_type: str | None = None) -> list[DemandForecast]:
        where, params = ("WHERE blood_type = ?", (blood_type,)) if blood_type else ("", ())
        rows = self._db.query(
            f"SELECT blood_type, week, doc FROM demand_forecasts {where}"
            " ORDER BY week, blood_type, centre_id",
            params,
        )
        return [
            load_model(DemandForecast, doc, "demand_forecasts", f"{blood}/{week}")
            for blood, week, doc in rows
        ]
