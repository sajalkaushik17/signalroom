import pytest

from app.adapters import AdapterError, parse_alertmanager, parse_generic
from app.normalized import AlertStatus, Severity

ALERTMANAGER_PAYLOAD = {
    "version": "4",
    "status": "firing",
    "receiver": "signalroom",
    "alerts": [
        {
            "status": "firing",
            "labels": {"alertname": "HighLatency", "service": "checkout", "severity": "critical"},
            "annotations": {"summary": "p99 latency is 2.4s", "description": "Checkout p99 above 1s for 5m"},
            "startsAt": "2026-12-17T10:00:00Z",
            "endsAt": "0001-01-01T00:00:00Z",
            "fingerprint": "abc123",
        },
        {
            "status": "resolved",
            "labels": {"alertname": "DiskFull", "job": "node-exporter", "severity": "warning"},
            "annotations": {},
            "startsAt": "2026-12-17T09:00:00Z",
            "endsAt": "2026-12-17T09:30:00Z",
            "fingerprint": "def456",
        },
    ],
}


def test_alertmanager_maps_fields():
    firing, resolved = parse_alertmanager(ALERTMANAGER_PAYLOAD)

    assert firing.service == "checkout"
    assert firing.title == "p99 latency is 2.4s"
    assert firing.message == "Checkout p99 above 1s for 5m"
    assert firing.severity == Severity.critical
    assert firing.status == AlertStatus.firing
    assert firing.signature == "HighLatency"
    assert firing.external_id == "abc123:2026-12-17T10:00:00Z:firing"
    assert firing.occurred_at.isoformat() == "2026-12-17T10:00:00+00:00"

    assert resolved.service == "node-exporter"  # falls back to the job label
    assert resolved.title == "DiskFull"  # falls back to the alert name
    assert resolved.severity == Severity.medium  # "warning"
    assert resolved.status == AlertStatus.resolved
    assert resolved.occurred_at.isoformat() == "2026-12-17T09:30:00+00:00"  # endsAt


def test_alertmanager_rejects_payload_without_alerts():
    with pytest.raises(AdapterError):
        parse_alertmanager({"status": "firing"})


def test_generic_defaults():
    (alert,) = parse_generic({"service": "api", "title": "Boom"})
    assert alert.severity == Severity.medium
    assert alert.status == AlertStatus.firing
    assert alert.signature == "Boom"
    assert alert.occurred_at.tzinfo is not None


@pytest.mark.parametrize(
    "payload",
    [{}, {"service": "api"}, {"service": "", "title": "x"}, {"service": "a", "title": "b", "severity": "huge"}],
)
def test_generic_rejects_invalid(payload):
    with pytest.raises(AdapterError):
        parse_generic(payload)
