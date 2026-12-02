# TMview Live Data Bridge

A lightweight Flask API that fetches live public trademark records from TMview through a rotating proxy pool and returns a normalized JSON response.

## Endpoints

- `GET /health` — Verifies outbound proxy connectivity and returns the active proxy exit IP (`egress_ip`).
- `GET /search?q=<term>&page=<n>` — Fetches live trademark results from TMview (`page` defaults to `1`).

## Local Setup

```bash
uv sync
copy .env.example .env
# Add your proxy credentials to .env