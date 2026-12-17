"""HTTP endpoints. Routes stay thin: parse input, call a service, shape output."""

import secrets
from collections.abc import Iterator
from typing import Any, Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .adapters import ADAPTERS, AdapterError
from .grouping import ingest_alerts, resolve_incident
from .models import Alert, Incident
from .schemas import IncidentDetail, IncidentOut, IngestResponse, Stats

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def get_session(request: Request) -> Iterator[Session]:
    """One database session per request, always closed afterwards."""
    with request.app.state.session_factory() as session:
        yield session


def require_token(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
) -> None:
    expected = request.app.state.settings.ingest_token
    # compare_digest takes the same time whether the first or last character
    # differs, so attackers can't guess the token one character at a time.
    if credentials is None or not secrets.compare_digest(credentials.credentials, expected):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid token. Send 'Authorization: Bearer <token>'.",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}


@router.post(
    "/v1/alerts/{source}",
    response_model=IngestResponse,
    status_code=202,
    dependencies=[Depends(require_token)],
    tags=["ingest"],
    summary="Receive alerts from a monitoring tool",
)
def receive_alerts(
    source: str,
    payload: dict[str, Any] = Body(
        ...,
        examples=[
            {
                "service": "orders-api",
                "title": "Connection pool exhausted (97/100 connections)",
                "severity": "high",
            }
        ],
    ),
    session: Session = Depends(get_session),
) -> IngestResponse:
    adapter = ADAPTERS.get(source)
    if adapter is None:
        raise HTTPException(404, f"Unknown source '{source}'. Supported: {', '.join(ADAPTERS)}.")
    try:
        alerts = adapter(payload)
    except AdapterError as e:
        raise HTTPException(422, f"Invalid {source} payload: {e}") from e

    result = ingest_alerts(session, alerts)
    return IngestResponse(**result.__dict__)


@router.get("/v1/incidents", response_model=list[IncidentOut], tags=["incidents"])
def list_incidents(
    status: Optional[Literal["open", "resolved"]] = None,
    service: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[Incident]:
    query = select(Incident).order_by(Incident.last_seen_at.desc(), Incident.id.desc()).limit(limit)
    if status:
        query = query.where(Incident.status == status)
    if service:
        query = query.where(Incident.service == service)
    return list(session.scalars(query))


@router.get("/v1/incidents/{incident_id}", response_model=IncidentDetail, tags=["incidents"])
def get_incident(incident_id: int, session: Session = Depends(get_session)) -> Incident:
    return _find_incident(session, incident_id)


@router.post(
    "/v1/incidents/{incident_id}/resolve",
    response_model=IncidentOut,
    dependencies=[Depends(require_token)],
    tags=["incidents"],
)
def resolve(incident_id: int, session: Session = Depends(get_session)) -> Incident:
    return resolve_incident(session, _find_incident(session, incident_id))


@router.get("/v1/stats", response_model=Stats, tags=["meta"])
def stats(session: Session = Depends(get_session)) -> Stats:
    alerts = session.scalar(select(func.count(Alert.id))) or 0
    incidents = session.scalar(select(func.count(Incident.id))) or 0
    open_incidents = session.scalar(select(func.count(Incident.id)).where(Incident.status == "open")) or 0
    reduction = round(100 * (1 - incidents / alerts), 1) if alerts else 0.0
    return Stats(
        alerts_received=alerts,
        incidents=incidents,
        open_incidents=open_incidents,
        noise_reduction_percent=max(reduction, 0.0),
    )


def _find_incident(session: Session, incident_id: int) -> Incident:
    incident = session.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(404, f"Incident {incident_id} not found.")
    return incident
