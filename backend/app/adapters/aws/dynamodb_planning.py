"""DynamoDB repositories for campaign recommendations, campaigns and forecasts."""

from boto3.dynamodb.conditions import Attr, Key

from app.adapters.aws.dynamodb_table import DynamoTable, to_item
from app.domain.models import Campaign, CampaignRecommendation, DemandForecast


class DynamoCampaignRecommendationRepository:
    def __init__(self, table: DynamoTable) -> None:
        self._table = table

    def put(self, rec: CampaignRecommendation) -> None:
        self._table.put(to_item(rec))

    def get(self, rec_id: str) -> CampaignRecommendation | None:
        return self._table.get(CampaignRecommendation, {"rec_id": rec_id})

    def delete(self, rec_id: str) -> None:
        self._table.delete({"rec_id": rec_id})

    def list(
        self, week: str | None = None, status: str | None = None
    ) -> list[CampaignRecommendation]:
        condition = None
        for name, value in (("week", week), ("status", status)):
            if value is not None:
                part = Attr(name).eq(value)
                condition = condition & part if condition else part
        found = self._table.scan(CampaignRecommendation, condition)
        return sorted(found, key=lambda rec: rec.rec_id)


class DynamoCampaignHistoryRepository:
    def __init__(self, table: DynamoTable) -> None:
        self._table = table

    def add(self, campaign: Campaign) -> None:
        self._table.put(to_item(campaign))

    def all(self) -> list[Campaign]:
        found = self._table.scan(Campaign)
        return sorted(found, key=lambda campaign: (campaign.date, campaign.campaign_id))


class DynamoForecastRepository:
    """Key: blood type, then week and centre together, because each centre has a forecast."""

    def __init__(self, table: DynamoTable) -> None:
        self._table = table

    def put(self, f: DemandForecast) -> None:
        self._table.put(to_item(f, week_centre=f"{f.week}#{f.centre_id}"))

    def list(self, blood_type: str | None = None) -> list[DemandForecast]:
        if blood_type:
            found = self._table.query(DemandForecast, Key("blood_type").eq(blood_type))
        else:
            found = self._table.scan(DemandForecast)
        return sorted(found, key=lambda f: (f.week, f.blood_type.value, f.centre_id))
