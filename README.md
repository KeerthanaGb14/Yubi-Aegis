# Yubi Aegis — Autonomous Portfolio Management System

**Problem Statement 5 | Yubi Engineering Campus Challenge**

Yubi Aegis is a deterministic, synthetic-market portfolio-management simulator with a FastAPI service, SQLite persistence, and a React/TypeScript operations dashboard. It is an engineering demonstration, not an investment product, brokerage, financial recommendation engine, or production financial-services control system.

## What is implemented

- Nine cooperating roles: Client Profile, Market Intelligence, Portfolio Strategy, Risk Management, Suitability, Compliance, Rebalancing, Execution, and Audit/Monitoring/Aggregation. Implementations are separated under `backend/src/yubi_aegis/agents/` by responsibility; `agents/core.py` remains a compatibility facade for existing imports.
- Immutable `ClientProfile`, `PortfolioSnapshot`, `TradeProposal`, `Evaluation`, `TradeRecord`, `LedgerEvent`, and `AgentMessage` contracts. Agents return decisions; only the Execution Agent applies portfolio state transitions.
- Independent Suitability and hard Compliance gates. Execution independently recomputes both checks and refuses a caller-supplied failed, forged, stale, or duplicate approval.
- Decimal cash, prices and quantities; cent accounting; conservative BUY quantity rounding down and SELL rounding up; 0.10% fee plus 0.10% slippage on each fill.
- Risk-aware inverse-volatility defensive allocation with a 1% volatility floor, client-specific equity caps, restrictions, and a cash reserve.
- In-memory simulation followed by transactional bulk persistence to SQLite. Persisted ledger events are replayed from initial capital and compared with persisted ending cash and holdings before the simulation is marked `COMPLETED_VERIFIED`.
- Idempotent simulation requests, a single-process simulation lock, strict Pydantic bounds, pagination, explicit status values, and a same-origin Nginx `/api` reverse proxy.
- Seven dashboard views: overview, client directory, individual portfolio, agent activity, trade explorer, simulation control, and risk/compliance. KPI values, tables, and the NAV series are loaded from the API.

## Fastest run: Docker Compose

Prerequisites: Docker Desktop with the Compose plugin, and internet access for the first image build (base images and pinned npm packages must be downloaded).

```bash
docker compose up --build
```

Open **http://localhost:8080**. The API documentation is at **http://localhost:8000/docs** when running the backend directly (or expose backend port 8000 from Compose for API exploration). The SQLite database is stored in the named `aegis-data` volume. The Compose file explicitly builds `backend/Dockerfile` and `frontend/Dockerfile`; Compose is the supported full-stack container entry point. Stop with `Ctrl+C`; remove the database volume only with `docker compose down -v`.

## Windows local development (PowerShell)

```powershell
# 1. Extract the ZIP, then open PowerShell in the yubi-aegis folder.
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip==25.3
pip install -r backend\requirements.lock
pip install -r backend\requirements-dev.lock

# Terminal 1 — backend
$env:PYTHONPATH = "backend\src"
$env:DATABASE_URL = "sqlite:///./data/yubi_aegis.db"
New-Item -ItemType Directory -Force data | Out-Null
uvicorn yubi_aegis.main:app --app-dir backend\src --reload --port 8000

# Terminal 2 — frontend
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**. The Vite development server proxies `/api` and `/health` to `localhost:8000`.

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process Bypass` in that terminal and activate again. For Git Bash, the equivalent environment activation is `source .venv/Scripts/activate` and backend environment is `export PYTHONPATH=backend/src DATABASE_URL=sqlite:///./data/yubi_aegis.db`.

### Git Bash commands (Windows)

```bash
py -3.12 -m venv .venv
source .venv/Scripts/activate
pip install -r backend/requirements-dev.lock
mkdir -p data
export PYTHONPATH=backend/src
export DATABASE_URL=sqlite:///./data/yubi_aegis.db  # optional; default resolves to the repository data/ directory
# Terminal 1
uvicorn yubi_aegis.main:app --app-dir backend/src --reload --port 8000
# Terminal 2
cd frontend
npm ci
npm run dev
```

## Run tests and simulations

```bash
cd backend
# With the project venv activated:
$env:PYTHONPATH = "src"
pytest -q
python -m yubi_aegis.cli --clients 50 --days 504 --output ../artifacts/baseline.json
python -m yubi_aegis.cli --clients 50 --days 504 --stress --output ../artifacts/stress.json
```

The test extra includes Hypothesis. The property suite is `backend/tests/test_properties.py`; it exercises generated mandate constraints, allocation feasibility, randomized trade proposals, restricted assets, and conservative quantity rounding. It is automatically skipped if Hypothesis is not installed. `requirements-dev.lock` includes the pinned test dependencies.

## API quick reference

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| POST | `/api/simulations/run` | Start run; accepts `Idempotency-Key` header |
| GET | `/api/simulations` | Paginated run history |
| GET | `/api/simulations/{id}` | Run status and summary |
| GET | `/api/dashboard` | Latest verified dashboard metrics |
| GET | `/api/metrics` | Aggregate quantitative metrics |
| GET | `/api/compliance` | Explicit compliance verification status |
| GET | `/api/clients`, `/api/portfolios` | Paginated client/portfolio results |
| GET | `/api/clients/{id}` | One client result |
| GET | `/api/portfolios/{id}` | One portfolio result |
| GET | `/api/trades` | Paginated executed trades |
| GET | `/api/audit` | Paginated agent messages |
| GET | `/api/snapshots` | Paginated daily portfolio snapshots |

Example run body:

```json
{"num_clients":50,"horizon_days":504,"seed":20261205,"stress":false}
```

Bounds: `1 <= num_clients <= 1000`; `1 <= horizon_days <= 2520`. Invalid requests return HTTP 422. Reusing an idempotency key with a different request returns HTTP 409. Simulation statuses are `RUNNING`, `COMPLETED_VERIFIED`, or `FAILED_INVARIANT_BREACH`; the compliance endpoint returns `UNEXECUTED` before a verified run.

## GitHub setup

```bash
git init
git add .
git commit -m "Build Yubi Aegis portfolio management platform"
git branch -M main
git remote add origin https://github.com/<YOUR-USERNAME>/<YOUR-REPOSITORY>.git
git push -u origin main
```

Create the public or reviewer-accessible repository first and replace the URL placeholder. Do not fabricate historical commits or backdate work. Submit the exact frozen commit SHA required by the challenge; do not push after the official cutoff.

## Reproducibility and known environment limits

- Backend runtime and transitive dependencies are pinned in `backend/requirements.lock`; test dependencies are pinned in `backend/requirements-dev.lock`.
- Frontend direct dependencies and the complete npm dependency graph are pinned in `frontend/package.json` and `frontend/package-lock.json`. Use `npm ci` for a clean, reproducible frontend install.
- Docker Engine was not installed in the authoring environment; image build, container startup, Nginx routing, and browser-based end-to-end checks therefore remain unverified here. Run `docker compose up --build` on a machine with Docker Desktop to validate the full container path.
- Synthetic market paths are seeded and reproducible. Returns are not forecasts or evidence of investment alpha. The 504-day horizon is a two-year trading-day simulation assumption.

## Architecture and assumptions

The original ZIP audit is documented in [`docs/ORIGINAL_IMPLEMENTATION_AUDIT.md`](docs/ORIGINAL_IMPLEMENTATION_AUDIT.md). See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/QUANTITATIVE_MODEL.md`](docs/QUANTITATIVE_MODEL.md), [`docs/VALIDATION.md`](docs/VALIDATION.md), and [`docs/API.md`](docs/API.md). The official assignment PDF is authoritative; candidate-specific submission fields remain placeholders in `SUBMISSION.md` until supplied.
