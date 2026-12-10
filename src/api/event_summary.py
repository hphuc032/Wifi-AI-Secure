"""Read response for dashboard event counts."""

from datetime import date as UTCDate
from typing import Annotated

from pydantic import BaseModel, Field

from src.api.schemas import Probability


Count = Annotated[int, Field(ge=0)]


class DistributionEntry(BaseModel):
    category: str
    count: Count


class DailyEventCount(BaseModel):
    date: UTCDate
    total_events: Count
    total_alerts: Count


class EventSummary(BaseModel):
    total_events: Count
    total_alerts: Count
    non_alert_events: Count
    alert_rate: Probability | None
    label_distribution: list[DistributionEntry]
    source_distribution: list[DistributionEntry]
    timeline: list[DailyEventCount]
