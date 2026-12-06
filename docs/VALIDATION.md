# Validation & QA Record

This file records only commands executed in the authoring environment. It must be updated after a different machine runs the Docker and browser checks.

## Authoring environment

- Python 3.13.5
- Node.js 22.16.0 / npm 10.9.2
- pytest 9.0.2, FastAPI 0.128.2, Pydantic 2.13.5, SQLAlchemy 2.0.50
- Docker Engine: unavailable (`docker: command not found`)
- npm registry: unreachable from the authoring environment (DNS/network failure); frontend dependencies could not be installed. The supplied `frontend/package-lock.json` is retained and the CI workflow uses `npm ci`.

## Backend test results

The backend suite was run after the architecture-review rework with:

```bash
cd backend
PYTHONPATH=src pytest -q
```

Latest rework local run: **65 passed, 1 skipped**. The Hypothesis module is guarded with `pytest.importorskip`; because Hypothesis is not installed in this environment and package downloads are blocked, its generated mandate, allocation, proposal, restriction, and rounding checks are not executed here. A deterministic 10,000-case cash arithmetic fuzz test and the adversarial unit/integration tests do run. Install `backend/requirements-dev.lock` on a connected machine and rerun pytest to execute the Hypothesis properties.

API integration tests use FastAPI TestClient and a local SQLite database. They exercise health, request validation, simulation completion, idempotency replay, key/request conflict, client/snapshot persistence, and dashboard status. The persistence path reads persisted ledger rows back and reconstructs ending cash and holdings before marking the run verified.

## Simulation benchmark record

Final-source measurements executed with `SimulationEngine(seed=20261205)` and 50 clients × 504 days in this authoring container. Runtime is wall-clock and machine-specific.

| Scenario | Runtime | Executed trades | Rejected proposals | Invariant checks | Compliance breaches | Unsuitable executed trades | Average client return | Maximum client drawdown | Average annualized volatility |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 3.0181 s | 2,008 | 1,625 | 25,200 | 0 | 0 | −7.9212% | 18.0108% | 5.4871% |
| Stress | 5.5473 s | 4,774 | 5,336 | 25,200 | 0 | 0 | −23.8713% | 39.8311% | 8.0836% |

These are observed final-source CLI measurements from Python 3.13.5 in the authoring container. CLI report artifacts are included under `artifacts/`; they contain aggregate and client-level summaries, not the full raw event stream. The API integration suite separately exercises transactional persistence and persisted-ledger replay using smaller runs. A full 50-client/504-day baseline was also run through the live Uvicorn API: 4.70 seconds end-to-end, status `COMPLETED_VERIFIED`, with 50 client results, 2,008 trades, 65,122 agent messages, 25,200 snapshots, 2,008 ledger events, and one idempotency key persisted. A direct Uvicorn smoke test also exercised health, `UNEXECUTED` compliance state, a 3-client/12-day stress run, dashboard, clients, trades, agent audit, snapshots, and OpenAPI; the resulting SQLite file contained 1 simulation, 3 client results, 8 trades, 108 agent messages, 36 daily snapshots, 8 ledger events, and 1 idempotency key. These are synthetic outcomes, not investment performance evidence.

## Not verified in this environment

- Frontend unit tests and TypeScript production build: not run; npm registry unavailable and dependencies could not be installed.
- Docker image build, Compose startup, Nginx reverse proxy, container health checks: not run; Docker Engine unavailable.
- Browser automation and visual regression: not run; no browser automation environment configured.
- A fresh extraction of the reworked `Yubi-Aegis-Final.zip` is part of the packaging check. The 1-client/3-day CLI smoke run completed with `COMPLETED_VERIFIED`, 2 executed trades, 3 invariant checks, zero compliance breaches, and zero unsuitable executed trades. Frontend and Docker startup remain unverified for the reasons above.

## Required final-machine checks

```bash
python -m pip install -r backend/requirements-dev.lock
cd backend
$env:PYTHONPATH = "src"
pytest -q
python -m yubi_aegis.cli --clients 50 --days 504 --output ../artifacts/baseline.json
python -m yubi_aegis.cli --clients 50 --days 504 --stress --output ../artifacts/stress.json
cd ../frontend
npm ci
npm test -- --run
npm run build
cd ..
docker compose up --build
```

Then open `http://localhost:8080`, run a baseline and stress simulation, verify the dashboard, client directory, agent stream, trade explorer, and compliance view, and inspect `http://localhost:8000/docs` when running the backend directly. Save the actual outputs and update this file; do not replace missing checks with assumed success.
