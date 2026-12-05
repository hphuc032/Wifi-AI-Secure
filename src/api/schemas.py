from datetime import datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, field_validator


NonBlankString = Annotated[str, Field(strict=True, pattern=r"\S")]
Probability = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
AnomalyScore = Annotated[float, Field(strict=True, allow_inf_nan=False)]


class _PredictionFields(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    predicted_label: NonBlankString
    confidence: Probability | None = None
    model_name: NonBlankString
    model_version: NonBlankString


class PredictionRecord(_PredictionFields):
    anomaly_score: AnomalyScore | None = None


class DetectionEvent(_PredictionFields):
    event_id: NonBlankString
    timestamp: AwareDatetime
    source: NonBlankString
    alert: Annotated[bool, Field(strict=True)]
    details: dict[str, JsonValue]

    @field_validator("timestamp", mode="before")
    @classmethod
    def require_iso_timestamp(cls, value: object) -> object:
        if isinstance(value, datetime) or (isinstance(value, str) and "T" in value):
            return value
        raise ValueError("timestamp must be an ISO-8601 datetime with an explicit offset")
