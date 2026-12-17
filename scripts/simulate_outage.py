"""Sends a realistic alert storm to a Signalroom server.

Three real problems happen at once, and the monitoring tools fire 40 noisy
alerts about them, each with different numbers, ids and pod names. Signalroom
should turn them into 3 incidents.

    python scripts/simulate_outage.py
    python scripts/simulate_outage.py --url https://your-demo.onrender.com --token <token>
"""

import argparse
import random
import uuid

import httpx

PROBLEMS = [
    # (how many alerts, function producing one generic alert)
    (
        18,
        lambda: {
            "service": "orders-api",
            "title": f"Connection pool exhausted ({random.randint(95, 100)}/100 connections)",
            "message": f"pod orders-api-{uuid.uuid4().hex[:6]} waited {random.randint(200, 900)}ms for a connection",
            "severity": random.choice(["high", "high", "critical"]),
            "labels": {"pod": f"orders-api-{uuid.uuid4().hex[:6]}", "region": "ap-south-1"},
        },
    ),
    (
        12,
        lambda: {
            "service": "payments",
            "title": f"Payment provider timeout after {random.choice([5000, 10000, 30000])}ms",
            "message": f"request {uuid.uuid4()} to 10.0.{random.randint(1, 9)}.{random.randint(2, 250)}:443 timed out",
            "severity": "critical",
        },
    ),
]


def checkout_latency_alerts(count: int) -> dict:
    """The third problem arrives as one Prometheus Alertmanager batch."""
    return {
        "version": "4",
        "status": "firing",
        "alerts": [
            {
                "status": "firing",
                "labels": {"alertname": "CheckoutHighLatency", "service": "checkout", "severity": "warning"},
                "annotations": {"summary": f"p99 latency is {random.uniform(1.2, 4.0):.2f}s"},
                "startsAt": "2026-12-17T10:00:00Z",
                "fingerprint": f"lat{n:03d}",
            }
            for n in range(count)
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--token", default="dev-token")
    args = parser.parse_args()

    headers = {"Authorization": f"Bearer {args.token}"}
    alerts = [make() for count, make in PROBLEMS for _ in range(count)]
    random.shuffle(alerts)  # real storms arrive interleaved

    with httpx.Client(base_url=args.url, headers=headers, timeout=60) as client:
        before = client.get("/v1/stats").json()
        for alert in alerts:
            client.post("/v1/alerts/generic", json=alert).raise_for_status()
        client.post("/v1/alerts/alertmanager", json=checkout_latency_alerts(10)).raise_for_status()

        sent = len(alerts) + 10
        after = client.get("/v1/stats").json()
        new_incidents = after["incidents"] - before["incidents"]
        print(f"Sent {sent} alerts -> {new_incidents} incidents")
        for incident in client.get("/v1/incidents", params={"limit": new_incidents}).json():
            print(f"  #{incident['id']:<4} {incident['severity']:<8} {incident['service']:<11} "
                  f"{incident['alert_count']:>3} alerts  {incident['title']}")


if __name__ == "__main__":
    main()
