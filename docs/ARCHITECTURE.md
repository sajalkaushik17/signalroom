# Architecture

Signalroom receives alerts from monitoring tools, groups the ones that describe the same
underlying problem into **incidents**, and (from phase 2) uses an LLM to explain each incident.

## Request flow

```mermaid
flowchart LR
    AM[Prometheus Alertmanager] -->|webhook| API
    GEN[Scripts / custom tools] -->|webhook| API
    subgraph Signalroom
        API[POST /v1/alerts/:source] --> AD[Adapter<br/>tool format → NormalizedAlert]
        AD --> FP[Fingerprint<br/>normalize + hash]
        FP --> GR[Grouping<br/>attach or open incident]
        GR --> DB[(Postgres / SQLite)]
        DB --> READ[GET /v1/incidents, /v1/stats]
    end
    READ --> UI[Dashboard / landing page]
```

## Components

| Module | Responsibility |
|---|---|
| `app/adapters.py` | Translate each tool's webhook JSON into one internal shape (`NormalizedAlert`) |
| `app/fingerprint.py` | Compute a fault signature: strip the variable parts of a message, then hash |
| `app/grouping.py` | Attach alerts to the open incident for their fingerprint, or open a new one |
| `app/models.py` | `Incident` and `Alert` tables, with the constraints that keep data correct |
| `app/routes.py` | Thin HTTP layer: authenticate, parse, call a service, shape the response |
| `app/main.py` | App factory: wires settings, database and routes together |

## Design decisions

### 1. Group by normalized fault signature
**Problem:** one fault produces dozens of alerts that differ only in numbers, ids and hostnames.
**Decision:** lowercase the alert's identifying text, replace UUIDs, IPs, hex ids, quoted values
and numbers with placeholders, then hash `service | normalized text`. Alertmanager alerts use
the rule name (`alertname`) instead, since their summaries embed live values. Senders can pass an
explicit `fingerprint` when they know better.
**Trade-off:** two genuinely different problems with the same normalized text merge. Phase 3 adds
embeddings to catch the opposite case: one problem described in different words.

### 2. The database enforces "one open incident per fingerprint"
**Problem:** with several server processes, two alerts for a new problem can arrive at the same
moment. Both look for an open incident, find none, and both create one.
**Decision:** a *partial unique index* on `fingerprint WHERE status = 'open'`. The second insert
fails; grouping rolls back and retries once, and the retry finds the first incident. Covered by
`test_race_for_a_new_incident_ends_with_one_incident`.
**Why not a lock in code:** an in-process lock doesn't protect against a second server.

### 3. Idempotent ingestion
**Problem:** monitoring tools retry webhooks after timeouts, so the same event can arrive twice.
**Decision:** a unique constraint on `(source, external_id)`. Repeats are counted as `duplicates`
and not stored again.

### 4. One commit per alert
A batch of alerts is processed one alert per transaction. A bad alert or a lost race affects only
that alert, and retries stay simple. Batches are small (Alertmanager groups alerts), so the extra
commits are cheap.

### 5. Adapters at the edge
Each tool's format is handled in exactly one function. Grouping, storage and the AI layer only see
`NormalizedAlert`. Adding Sentry or Grafana is a new adapter plus a test, with no other changes.

### 6. SQLite locally, Postgres in production
SQLAlchemy runs the same code on both. Local development needs no database server. CI runs the
whole test suite on both databases. Two differences are handled explicitly: SQLite drops timezones
(`UTCDateTime` restores them), and JSON columns become `JSONB` on Postgres.

### 7. `202 Accepted` for ingestion
Grouping happens before the response. AI enrichment (phase 2) runs afterwards in a background
worker, so webhook senders never wait on an LLM. `202` signals that more processing follows.
