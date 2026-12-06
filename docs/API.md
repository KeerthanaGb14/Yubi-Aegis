# API Contract

Interactive OpenAPI is available at `http://localhost:8000/docs` when the backend port is exposed locally.

## Simulation request

`POST /api/simulations/run`

```json
{
  "num_clients": 50,
  "horizon_days": 504,
  "seed": 20261205,
  "stress": false
}
```

Optional header: `Idempotency-Key: <unique-client-token>`. The same key and same request returns the original simulation ID; the same key with a different request returns HTTP 409. A concurrent simulation request receives HTTP 409. `num_clients` must be 1–1000 and `horizon_days` 1–2520; invalid fields or extra fields return HTTP 422.

## Response and status

Successful submission returns HTTP 202 with `simulation_id`, `status`, `runtime_seconds`, `trade_count`, and `invariant_checks`. Status values: `RUNNING`, `COMPLETED_VERIFIED`, `FAILED_INVARIANT_BREACH`. `/api/compliance` returns `UNEXECUTED` and null counts before any verified run.

## Read endpoints

- `/health`
- `/api/simulations?limit=20&offset=0`
- `/api/simulations/{simulation_id}`
- `/api/dashboard`
- `/api/metrics`
- `/api/compliance`
- `/api/clients?simulation_id=...&limit=50&offset=0`
- `/api/portfolios?simulation_id=...&limit=50&offset=0`
- `/api/clients/{client_id}?simulation_id=...`
- `/api/portfolios/{client_id}?simulation_id=...`
- `/api/trades?simulation_id=...&client_id=...&limit=50&offset=0`
- `/api/audit?simulation_id=...&client_id=...&limit=50&offset=0`
- `/api/snapshots?simulation_id=...&client_id=...&limit=100&offset=0`

Paginated collection responses use `{total, limit, offset, items}`. The dashboard reads only the latest `COMPLETED_VERIFIED` run.
