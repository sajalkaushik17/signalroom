"""The one alert shape the rest of Signalroom understands.

Every monitoring tool sends alerts in its own JSON format. Adapters
(adapters.py) translate each format into a NormalizedAlert, so grouping,
storage and (later) the AI layer never deal with tool-specific details.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"

    @property
    def rank(self) -> int:
        """Higher number = more severe. Used to escalate an incident."""
        return SEVERITY_RANK[self]


SEVERITY_RANK = {
    Severity.info: 0,
    Severity.low: 1,
    Severity.medium: 2,
    Severity.high: 3,
    Severity.critical: 4,
}


class AlertStatus(str, Enum):
    firing = "firing"
    resolved = "resolved"


@dataclass
class NormalizedAlert:
    source: str  # which adapter produced it, e.g. "generic", "alertmanager"
    service: str  # the system that is affected, e.g. "orders-api"
    title: str
    message: str
    severity: Severity
    status: AlertStatus
    occurred_at: datetime
    # The text that identifies "the same problem" (see fingerprint.py).
    signature: str
    # The source's own id for this event, used to ignore repeated deliveries.
    external_id: Optional[str] = None
    # Lets a sender choose its own grouping key, overriding the computed one.
    fingerprint_override: Optional[str] = None
    labels: dict[str, str] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
