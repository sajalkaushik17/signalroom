"""Adapters: translate each monitoring tool's webhook format into NormalizedAlerts.

Adding a new tool (Sentry, Grafana, Datadog...) means adding one function here
and one entry in ADAPTERS. Nothing else in the codebase changes.
"""

from datetime import datetime, timezone
from typing import Any, Callable, Optional

from pydantic import BaseModel, Field, ValidationError

from .normalized import AlertStatus, NormalizedAlert, Severity


class AdapterError(ValueError):
    """The payload doesn't match the format this source sends."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Generic: Signalroom's own simple format, for scripts and custom tools.
# ---------------------------------------------------------------------------


class GenericAlert(BaseModel):
    id: Optional[str] = Field(default=None, description="Your id for this event; repeats are ignored")
    service: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=500)
    message: str = Field(default="", max_length=10_000)
    severity: Severity = Severity.medium
    status: AlertStatus = AlertStatus.firing
    fingerprint: Optional[str] = Field(default=None, max_length=200, description="Optional grouping key")
    labels: dict[str, str] = Field(default_factory=dict)
    occurred_at: Optional[datetime] = None


def parse_generic(payload: dict[str, Any]) -> list[NormalizedAlert]:
    try:
        alert = GenericAlert.model_validate(payload)
    except ValidationError as e:
        raise AdapterError(str(e)) from e
    return [
        NormalizedAlert(
            source="generic",
            service=alert.service,
            title=alert.title,
            message=alert.message,
            severity=alert.severity,
            status=alert.status,
            occurred_at=alert.occurred_at or _now(),
            signature=alert.title,
            external_id=alert.id,
            fingerprint_override=alert.fingerprint,
            labels=alert.labels,
            raw=payload,
        )
    ]


# ---------------------------------------------------------------------------
# Prometheus Alertmanager webhook (version 4). One request carries a batch.
# https://prometheus.io/docs/alerting/latest/configuration/#webhook_config
# ---------------------------------------------------------------------------

_ALERTMANAGER_SEVERITY = {
    "critical": Severity.critical,
    "page": Severity.critical,
    "error": Severity.high,
    "high": Severity.high,
    "warning": Severity.medium,
    "medium": Severity.medium,
    "low": Severity.low,
    "info": Severity.info,
    "none": Severity.info,
}


def _parse_time(value: Optional[str]) -> Optional[datetime]:
    # Alertmanager uses "0001-01-01T00:00:00Z" to mean "not set".
    if not value or value.startswith("0001-"):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_alertmanager(payload: dict[str, Any]) -> list[NormalizedAlert]:
    alerts = payload.get("alerts")
    if not isinstance(alerts, list):
        raise AdapterError("Alertmanager payload must contain an 'alerts' list.")

    parsed = []
    for item in alerts:
        if not isinstance(item, dict):
            raise AdapterError("Each alert must be an object.")
        labels = {str(k): str(v) for k, v in (item.get("labels") or {}).items()}
        annotations = item.get("annotations") or {}
        alertname = labels.get("alertname", "UnnamedAlert")
        status = AlertStatus.resolved if item.get("status") == "resolved" else AlertStatus.firing
        starts_at = _parse_time(item.get("startsAt"))
        ends_at = _parse_time(item.get("endsAt"))
        occurred_at = (ends_at if status == AlertStatus.resolved else starts_at) or _now()
        am_fingerprint = item.get("fingerprint")

        parsed.append(
            NormalizedAlert(
                source="alertmanager",
                service=labels.get("service") or labels.get("job") or "unknown",
                title=annotations.get("summary") or alertname,
                message=annotations.get("description") or annotations.get("summary") or "",
                severity=_ALERTMANAGER_SEVERITY.get(labels.get("severity", "").lower(), Severity.medium),
                status=status,
                occurred_at=occurred_at,
                # The alert rule's name identifies the problem; the summary
                # text often contains changing values.
                signature=alertname,
                external_id=(
                    f"{am_fingerprint}:{item.get('startsAt')}:{status.value}" if am_fingerprint else None
                ),
                labels=labels,
                raw=item,
            )
        )
    return parsed


ADAPTERS: dict[str, Callable[[dict[str, Any]], list[NormalizedAlert]]] = {
    "generic": parse_generic,
    "alertmanager": parse_alertmanager,
}
