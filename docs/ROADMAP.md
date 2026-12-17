# Roadmap

Signalroom is built in public, in small shippable phases.

## Phase 1: Ingest and group ✅

- [x] Webhook ingestion: generic JSON and Prometheus Alertmanager
- [x] Fault-signature fingerprinting (numbers, ids, IPs, hex, quoted values normalized)
- [x] Grouping into incidents with severity escalation and auto-resolve
- [x] Idempotent ingestion (repeated webhook deliveries stored once)
- [x] Race-safe incident creation (partial unique index + retry)
- [x] Bearer-token authentication for write endpoints
- [x] Incidents and stats API
- [x] Outage simulator: 40 noisy alerts → 3 incidents
- [x] CI on SQLite and Postgres
- [x] Landing page

## Phase 2: AI incident summaries

- [ ] Background worker with a Postgres job queue (`FOR UPDATE SKIP LOCKED`), so webhooks never wait on an LLM
- [ ] LLM summary per incident: what's happening, likely cause, suggested owner (structured output)
- [ ] Pluggable model providers: local models via Ollama, hosted models for the live demo
- [ ] Schema migrations with Alembic

## Phase 3: Memory and notifications

- [ ] Embeddings for every incident; "similar past incidents" with what fixed them (pgvector)
- [ ] Slack notifications for new and escalated incidents
- [ ] Projects with their own API keys (multi-tenancy)
- [ ] Sentry and Grafana adapters

## Phase 4: Ship it

- [ ] Live demo (Render + Neon Postgres) with a "simulate an outage" button
- [ ] Dashboard: incident list, timeline, AI summary
- [ ] Evals: score summaries and root-cause guesses against a labeled set of incidents
- [ ] Postmortem drafts generated from the incident timeline

## Later

- On-call schedules and routing rules
- Per-project rate limiting
- OpenTelemetry tracing
