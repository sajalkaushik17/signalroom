# Signalroom

**Turns alert storms into a short list of incidents.**

[![CI](https://github.com/sajalkaushik17/signalroom/actions/workflows/ci.yml/badge.svg)](https://github.com/sajalkaushik17/signalroom/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

When something breaks in production, monitoring tools fire dozens of alerts about the same fault,
each with slightly different numbers, ids and hostnames. Whoever is on call has to work out which
alerts are the same problem before they can start fixing anything.

Signalroom receives those alerts, recognizes which ones describe the same underlying fault, and
groups them into incidents. Next on the roadmap: an LLM that explains each incident, suggests a
likely cause and owner, and remembers how similar incidents were fixed before.

> **Status:** early and built in public. Phase 1 (ingest and group) is done.
> See the [roadmap](docs/ROADMAP.md).

## Demo

The outage simulator fires 40 noisy alerts about three real problems at once:

```
$ python scripts/simulate_outage.py
Sent 40 alerts -> 3 incidents
  #3    medium   checkout     10 alerts  p99 latency is 1.84s
  #2    critical payments     12 alerts  Payment provider timeout after 5000ms
  #1    critical orders-api   18 alerts  Connection pool exhausted (100/100 connections)
```

40 alerts become 3 things to look at: a 92.5% reduction in noise.

## How it works

1. **Ingest:** monitoring tools send webhooks to `POST /v1/alerts/{source}`. An adapter turns each
   tool's format into one internal shape. Supported today: Prometheus Alertmanager and a simple
   generic JSON format.
2. **Fingerprint:** the variable parts of each alert (numbers, UUIDs, IPs, hex ids, quoted values)
   are replaced with placeholders, and the result is hashed into a *fault signature*.
   `"Connection pool exhausted (97/100)"` and `"... (100/100)"` share one.
3. **Group:** alerts with the same signature join the open incident for it. The incident's
   severity escalates when a more severe alert arrives, and a resolved alert closes it.

Correctness details, such as retried webhooks and two servers racing to open the same incident,
are handled by database constraints. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the
design decisions and their trade-offs.

## Run it locally

Requires Python 3.12+.

```bash
git clone https://github.com/sajalkaushik17/signalroom.git
cd signalroom
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

uvicorn app.main:create_app --factory --reload
```

Open http://localhost:8000/docs for interactive API docs. In a second terminal:

```bash
python scripts/simulate_outage.py
```

Local development uses a SQLite file. Set `DATABASE_URL` to a Postgres URL for production
(see `.env.example`).

## API

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `POST` | `/v1/alerts/generic` | Bearer token | Send one alert in Signalroom's JSON format |
| `POST` | `/v1/alerts/alertmanager` | Bearer token | Prometheus Alertmanager webhook receiver |
| `GET` | `/v1/incidents` | | List incidents (`?status=open`, `?service=`, `?limit=`) |
| `GET` | `/v1/incidents/{id}` | | One incident with all of its alerts |
| `POST` | `/v1/incidents/{id}/resolve` | Bearer token | Resolve an incident manually |
| `GET` | `/v1/stats` | | Alerts received, incidents, noise reduction |

Send an alert:

```bash
curl -X POST http://localhost:8000/v1/alerts/generic \
  -H "Authorization: Bearer dev-token" \
  -H "Content-Type: application/json" \
  -d '{"service": "orders-api", "title": "Connection pool exhausted (97/100)", "severity": "high"}'
```

Point Alertmanager at Signalroom:

```yaml
receivers:
  - name: signalroom
    webhook_configs:
      - url: https://<your-signalroom-host>/v1/alerts/alertmanager
        http_config:
          authorization:
            credentials: <INGEST_TOKEN>
```

## Tests

```bash
python -m pytest
```

CI runs the suite against both SQLite and Postgres.

## Tech

Python · FastAPI · SQLAlchemy 2 · Postgres / SQLite · pytest · GitHub Actions

## License

MIT
