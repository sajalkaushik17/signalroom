"""Response shapes for the HTTP API."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class IngestResponse(BaseModel):
    accepted: int
    duplicates: int
    incidents_opened: int
    incident_ids: list[int]


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # build from ORM objects

    id: int
    fingerprint: str
    service: str
    title: str
    severity: str
    status: str
    alert_count: int
    first_seen_at: datetime
    last_seen_at: datetime
    resolved_at: Optional[datetime]


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    service: str
    title: str
    message: str
    severity: str
    status: str
    labels: dict[str, Any]
    occurred_at: datetime
    received_at: datetime


class IncidentDetail(IncidentOut):
    alerts: list[AlertOut]


class Stats(BaseModel):
    alerts_received: int
    incidents: int
    open_incidents: int
    noise_reduction_percent: float  # how many fewer things a human has to look at
