from datetime import datetime, timezone

import pytest

from app.fingerprint import fingerprint, normalize
from app.normalized import AlertStatus, NormalizedAlert, Severity


def make_alert(signature: str, service: str = "orders-api", override=None) -> NormalizedAlert:
    return NormalizedAlert(
        source="generic",
        service=service,
        title=signature,
        message="",
        severity=Severity.high,
        status=AlertStatus.firing,
        occurred_at=datetime.now(timezone.utc),
        signature=signature,
        fingerprint_override=override,
    )


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Connection pool exhausted (97/100)", "connection pool exhausted (<n>/<n>)"),
        ("Latency 1.25s above 0.5s", "latency <n>s above <n>s"),
        ("Request 3f2b8c1e-9d4a-4b7e-8f21-0c5a9e7d6b13 failed", "request <uuid> failed"),
        ("Cannot reach 10.0.4.17:5432", "cannot reach <ip>"),
        ("Commit a3f9c2d broke the build", "commit <hex> broke the build"),
        ("Key 'user:42' missing", "key <str> missing"),
        ("  Lots   of\tspace ", "lots of space"),
    ],
)
def test_normalize_replaces_variable_parts(raw, expected):
    assert normalize(raw) == expected


def test_same_problem_with_different_numbers_shares_a_fingerprint():
    a = make_alert("Connection pool exhausted (97/100)")
    b = make_alert("Connection pool exhausted (100/100)")
    assert fingerprint(a) == fingerprint(b)


def test_different_services_get_different_fingerprints():
    a = make_alert("Connection pool exhausted (97/100)", service="orders-api")
    b = make_alert("Connection pool exhausted (97/100)", service="billing-api")
    assert fingerprint(a) != fingerprint(b)


def test_different_problems_get_different_fingerprints():
    assert fingerprint(make_alert("Disk full on /var")) != fingerprint(make_alert("Connection refused"))


def test_override_wins():
    assert fingerprint(make_alert("anything", override="my-key")) == "my-key"
