from tests.conftest import AUTH
from tests.test_adapters import ALERTMANAGER_PAYLOAD


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


# --- Authentication -------------------------------------------------------


def test_ingest_requires_token(client):
    body = {"service": "api", "title": "Boom"}
    assert client.post("/v1/alerts/generic", json=body).status_code == 401
    wrong = {"Authorization": "Bearer nope"}
    assert client.post("/v1/alerts/generic", json=body, headers=wrong).status_code == 401


def test_unknown_source_is_404(client):
    assert client.post("/v1/alerts/carrier-pigeon", json={}, headers=AUTH).status_code == 404


def test_invalid_payload_is_422(client):
    assert client.post("/v1/alerts/generic", json={"title": "no service"}, headers=AUTH).status_code == 422


# --- Grouping -------------------------------------------------------------


def test_first_alert_opens_an_incident(send, client):
    result = send()
    assert result["accepted"] == 1
    assert result["incidents_opened"] == 1

    (incident,) = client.get("/v1/incidents").json()
    assert incident["status"] == "open"
    assert incident["alert_count"] == 1
    assert incident["service"] == "orders-api"


def test_same_problem_groups_into_one_incident(send, client):
    first = send(title="Connection pool exhausted (97/100)")
    second = send(title="Connection pool exhausted (100/100)")

    assert second["incidents_opened"] == 0
    assert second["incident_ids"] == first["incident_ids"]
    (incident,) = client.get("/v1/incidents").json()
    assert incident["alert_count"] == 2


def test_different_problem_opens_another_incident(send, client):
    send(title="Connection pool exhausted (97/100)")
    send(title="Disk full on /var/lib/postgresql")
    assert len(client.get("/v1/incidents").json()) == 2


def test_severity_escalates_but_never_drops(send, client):
    send(severity="medium")
    send(severity="critical")
    send(severity="low")
    (incident,) = client.get("/v1/incidents").json()
    assert incident["severity"] == "critical"


def test_repeated_delivery_is_stored_once(send, client):
    send(id="evt-1")
    again = send(id="evt-1")
    assert again["duplicates"] == 1
    assert again["accepted"] == 0
    (incident,) = client.get("/v1/incidents").json()
    assert incident["alert_count"] == 1


def test_resolved_alert_resolves_incident_and_next_firing_opens_a_new_one(send, client):
    send()
    send(status="resolved")
    (incident,) = client.get("/v1/incidents").json()
    assert incident["status"] == "resolved"
    assert incident["resolved_at"] is not None

    reopened = send()
    assert reopened["incidents_opened"] == 1
    assert len(client.get("/v1/incidents?status=open").json()) == 1


def test_alertmanager_batch(client):
    response = client.post("/v1/alerts/alertmanager", json=ALERTMANAGER_PAYLOAD, headers=AUTH)
    assert response.status_code == 202
    assert response.json()["accepted"] == 2
    # One firing alert opened an incident; the resolved one had nothing to resolve.
    assert response.json()["incidents_opened"] == 1


def test_race_for_a_new_incident_ends_with_one_incident(send, client, monkeypatch):
    """Simulates two servers seeing the same new problem at the same moment:
    the second one doesn't see the first one's incident and tries to create
    its own. The unique index rejects it, and the retry joins the existing one."""
    import app.grouping as grouping

    send()  # server A opens the incident
    real_lookup = grouping._open_incident
    calls = {"n": 0}

    def stale_lookup(session, fp):
        calls["n"] += 1
        return None if calls["n"] == 1 else real_lookup(session, fp)  # first look is stale

    monkeypatch.setattr(grouping, "_open_incident", stale_lookup)
    result = send()  # server B

    assert calls["n"] == 2  # it retried
    assert result["incidents_opened"] == 0
    (incident,) = client.get("/v1/incidents").json()
    assert incident["alert_count"] == 2


# --- Reading and resolving ------------------------------------------------


def test_incident_detail_lists_its_alerts(send, client):
    incident_id = send(title="Pool exhausted (1/100)")["incident_ids"][0]
    send(title="Pool exhausted (2/100)")

    detail = client.get(f"/v1/incidents/{incident_id}").json()
    assert [a["title"] for a in detail["alerts"]] == ["Pool exhausted (1/100)", "Pool exhausted (2/100)"]


def test_missing_incident_is_404(client):
    assert client.get("/v1/incidents/999").status_code == 404


def test_filter_by_status_and_service(send, client):
    send(service="orders-api")
    send(service="billing-api")
    send(service="billing-api", status="resolved")

    assert [i["service"] for i in client.get("/v1/incidents?status=open").json()] == ["orders-api"]
    assert len(client.get("/v1/incidents?service=billing-api").json()) == 1


def test_manual_resolve_requires_token(send, client):
    incident_id = send()["incident_ids"][0]
    assert client.post(f"/v1/incidents/{incident_id}/resolve").status_code == 401

    response = client.post(f"/v1/incidents/{incident_id}/resolve", headers=AUTH)
    assert response.status_code == 200
    assert response.json()["status"] == "resolved"


def test_stats_report_noise_reduction(send, client):
    for used in range(1, 10):
        send(title=f"Connection pool exhausted ({used}/100)")
    send(title="Disk full")

    stats = client.get("/v1/stats").json()
    assert stats == {
        "alerts_received": 10,
        "incidents": 2,
        "open_incidents": 2,
        "noise_reduction_percent": 80.0,
    }
