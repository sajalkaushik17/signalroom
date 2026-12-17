"""Turns incoming alerts into incidents. This is the heart of Signalroom.

For each alert:
  1. Already seen this exact event (same source + external id)? Skip it.
  2. Compute its fingerprint (fingerprint.py).
  3. Firing:   attach it to the OPEN incident with that fingerprint, or open
               a new incident. Escalate the incident's severity if needed.
     Resolved: resolve the open incident with that fingerprint, if any.
  4. Store the alert, linked to its incident.

Each alert is committed on its own. If two requests race (two servers both
open an incident for the same new problem), the database's unique
constraints reject the loser; we roll back and retry once, and the retry
finds the row the winner created.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .fingerprint import fingerprint
from .models import Alert, Incident
from .normalized import AlertStatus, NormalizedAlert, Severity


@dataclass
class IngestResult:
    accepted: int = 0
    duplicates: int = 0
    incidents_opened: int = 0
    incident_ids: list[int] = field(default_factory=list)


def ingest_alerts(session: Session, alerts: list[NormalizedAlert]) -> IngestResult:
    result = IngestResult()
    for alert in alerts:
        for attempt in range(2):
            try:
                _ingest_one(session, alert, result)
                session.commit()
                break
            except IntegrityError:
                session.rollback()
                if attempt == 1:
                    raise
    return result


def _ingest_one(session: Session, alert: NormalizedAlert, result: IngestResult) -> None:
    if alert.external_id and _already_stored(session, alert):
        result.duplicates += 1
        return

    fp = fingerprint(alert)
    now = datetime.now(timezone.utc)
    incident = _open_incident(session, fp)

    if alert.status == AlertStatus.firing:
        if incident is None:
            incident = Incident(
                fingerprint=fp,
                service=alert.service,
                title=alert.title,
                severity=alert.severity.value,
                status="open",
                alert_count=0,
                first_seen_at=alert.occurred_at,
                last_seen_at=alert.occurred_at,
            )
            session.add(incident)
            session.flush()  # sends the INSERT now, so the unique index is checked here
            result.incidents_opened += 1
        elif alert.severity.rank > Severity(incident.severity).rank:
            incident.severity = alert.severity.value
    elif incident is not None:
        incident.status = "resolved"
        incident.resolved_at = alert.occurred_at

    if incident is not None:
        incident.alert_count += 1
        incident.last_seen_at = max(incident.last_seen_at, alert.occurred_at)
        if incident.id not in result.incident_ids:
            result.incident_ids.append(incident.id)

    session.add(
        Alert(
            incident=incident,
            source=alert.source,
            external_id=alert.external_id,
            fingerprint=fp,
            service=alert.service,
            title=alert.title,
            message=alert.message,
            severity=alert.severity.value,
            status=alert.status.value,
            labels=alert.labels,
            raw=alert.raw,
            occurred_at=alert.occurred_at,
            received_at=now,
        )
    )
    session.flush()
    result.accepted += 1


def _already_stored(session: Session, alert: NormalizedAlert) -> bool:
    query = select(Alert.id).where(Alert.source == alert.source, Alert.external_id == alert.external_id)
    return session.scalar(query) is not None


def _open_incident(session: Session, fp: str) -> Optional[Incident]:
    query = select(Incident).where(Incident.fingerprint == fp, Incident.status == "open")
    return session.scalar(query)


def resolve_incident(session: Session, incident: Incident) -> Incident:
    if incident.status != "resolved":
        incident.status = "resolved"
        incident.resolved_at = datetime.now(timezone.utc)
        session.commit()
    return incident
