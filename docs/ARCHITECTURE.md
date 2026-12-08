# Architecture, Trust Boundaries & State Transitions

## System topology

```text
React / TypeScript dashboard
          │ same-origin HTTP
          ▼
       Nginx :8080 ─────── /api/* ───────► FastAPI :8000
                                                │
                                      bounded request + idempotency
                                                │
                                                ▼
                                   In-memory simulation coordinator
                                                │
            ┌───────────────────────────────────┼──────────────────────────────────┐
            ▼                                   ▼                                  ▼
     Client Profile                     Market Intelligence                 Risk Management
            │                                   │                                  │
            └───────────────────── immutable AgentMessage / snapshots ────────────┘
                                                │
                                                ▼
  Portfolio Strategy → Rebalancing → Suitability → Hard Compliance → Execution
                                                │
                                                ▼
                              Audit / Monitoring / Aggregation
                                                │
                                                ▼
                       Independent invariant check + ledger replay
                                                │
                                                ▼
                        SQLAlchemy bulk transaction → SQLite WAL
```

## Agent contracts

Agents consume frozen client profiles, immutable portfolio snapshots, and read-only market snapshots. They emit immutable decisions/messages with `agent_id`, `client_id`, `day`, `inputs_hash`, `decision`, and `rationale`. No upstream agent owns a mutable `PortfolioState` reference. `ExecutionAgent` is the only component that applies holdings/cash transitions.

## 1. System Overview

Yubi Aegis is an autonomous multi-agent portfolio management system that manages client portfolios through simulated market conditions.

Its primary objective is to generate portfolio decisions while enforcing client suitability, hard compliance constraints, and execution-level safeguards.

The system follows three core principles:

- **Separation of responsibilities:** Each agent performs a specific decision-making or validation task.
- **Controlled execution:** Only the Execution Agent can modify portfolio holdings and cash.
- **Verifiable state:** Executed trades are checked against portfolio invariants and independently reconciled with the persisted ledger.

## 2. Agent Responsibilities

| Agent | Module | Responsibility |
|---|---|---|
| Client Profile | `client_profile.py` | Validates client information and establishes the investment mandate, including risk profile, capital, horizon, equity limit, liquidity reserve, and restricted assets. |
| Market Intelligence | `market_intel.py` | Generates deterministic equity, debt, and gold market prices using a configured seed. Supports normal and stress-market scenarios. |
| Risk Management | `risk.py` | Evaluates portfolio NAV, equity exposure, and drawdown to identify portfolio risk conditions. |
| Portfolio Strategy | `strategy.py` | Calculates target asset allocations based on client mandates, equity limits, and asset volatility. |
| Rebalancing | `rebalancing.py` | Compares current holdings with target allocations and generates BUY and SELL proposals when rebalancing is required. |
| Suitability | `suitability.py` | Independently evaluates whether a proposed trade is appropriate for the client's investment mandate. |
| Compliance | `compliance.py` | Enforces hard policy constraints, including asset restrictions, client identity, valid quantities, available cash, holdings, and equity exposure limits. |
| Execution | `execution.py` | Revalidates approvals and atomically applies approved trades to portfolio state. |
| Audit and Monitoring | `audit.py` | Records agent decisions, input hashes, outcomes, and rationales for traceability. |
| Aggregation and Reporting | `reporting.py` | Calculates portfolio performance metrics, including returns, annualized volatility, Sharpe ratio, and maximum drawdown. |

## 3. Backend Module Responsibilities

The backend is located in `backend/src/yubi_aegis/`.

| Module | Responsibility |
|---|---|
| `api.py` | Exposes REST endpoints, validates simulation requests, controls execution, and retrieves persisted results. |
| `engine.py` | Orchestrates the simulation lifecycle, coordinates agents, processes trades, and performs invariant verification. |
| `domain.py` | Defines the core data structures, client profiles, portfolio state, market snapshots, trade proposals, and ledger events. |
| `invariants.py` | Checks portfolio constraints and verifies that state transitions and executed trades remain consistent. |
| `database.py` | Defines SQLAlchemy models, manages SQLite persistence, and independently reconciles persisted ledger events against final portfolio results. |
| `cli.py` | Supports running simulations directly from the command line. |
| `main.py` | Provides the application entry point. |

## 4. Simulation Workflow

A simulation follows this sequence:

1. **Initialize clients:** Load client mandates and create their initial portfolio states.
2. **Generate market data:** Produce deterministic daily asset prices for the configured simulation horizon.
3. **Assess risk:** Evaluate current portfolio exposure, NAV, and drawdown.
4. **Generate strategy:** Calculate target allocations according to each client's mandate.
5. **Rebalance:** Generate trade proposals based on the difference between current and target allocations.
6. **Evaluate suitability:** Check whether each proposed trade is appropriate for the client.
7. **Check compliance:** Apply mandatory policy restrictions before execution.
8. **Execute trades:** Process SELL proposals before BUY proposals. Each trade is independently revalidated before state mutation.
9. **Verify invariants:** Check portfolio state and reconcile executed trades.
10. **Generate reports:** Calculate client-level and aggregate performance metrics.

The workflow repeats for each simulated trading day.

## 5. Trade Validation and Execution

Suitability and compliance are independent validation layers.

**Suitability** evaluates whether a trade fits the client's risk profile, investment horizon, restricted assets, and liquidity requirements.

**Compliance** enforces hard constraints such as:

- Valid trade quantity and trade side.
- Restricted asset enforcement.
- Unique trade identifiers.
- Sufficient available cash.
- Sufficient holdings for SELL orders.
- Client and mandate identity consistency.
- Equity exposure remaining within the permitted ceiling.

The Execution Agent independently revalidates both suitability and compliance immediately before applying a trade. It does not rely solely on approval flags from upstream agents.

Portfolio state changes are applied atomically. Failed trades do not modify holdings or cash. SELL proposals are processed before BUY proposals, and a failed SELL cannot create spendable cash for a dependent BUY.

Financial calculations use `Decimal` arithmetic. Executed fills include the configured transaction fee and slippage.

## 6. Agent Communication and Trust Boundaries

Agents operate on immutable client profiles, portfolio snapshots, and market snapshots.

Agent decisions and messages contain information such as:

- Agent identifier.
- Client identifier.
- Simulation day.
- Input hash.
- Decision.
- Decision rationale.

Upstream agents generate proposals and evaluations; they do not directly modify portfolio state.

The Execution Agent is the only component responsible for applying portfolio cash and holdings transitions. This separation reduces the risk of unauthorized or inconsistent state changes.

## 7. Invariant Verification and Ledger Reconciliation

The system verifies portfolio correctness during execution and after persistence.

**Execution-time verification includes:**

- Nonnegative cash and holdings.
- Restricted asset enforcement.
- Equity exposure limits.
- Valid trade authorization.
- Unique trade identifiers.
- Client mandate isolation.

**Post-simulation verification:**

1. Simulation results are bulk-persisted through SQLAlchemy.
2. Persisted ledger events are read back from the database.
3. Events are checked for contiguous per-client sequence numbers and matching client profile hashes.
4. Cash and asset quantities are reconstructed from initial capital and recorded transactions.
5. Reconstructed balances are compared with the persisted final portfolio results.
6. The transaction is committed only after successful reconciliation.

A verification failure prevents successful completion and causes the result transaction to roll back.

## 8. API and Frontend

### Backend API

FastAPI exposes endpoints for:

| Endpoint | Purpose |
|---|---|
| `GET /health` | Backend health check |
| `POST /api/simulations/run` | Execute a simulation |
| `GET /api/simulations` | Retrieve simulation history |
| `GET /api/simulations/{simulation_id}` | Retrieve simulation details |
| `GET /api/dashboard` | Retrieve dashboard summary and KPIs |
| `GET /api/metrics` | Retrieve performance metrics |
| `GET /api/compliance` | Retrieve compliance verification status |
| `GET /api/clients` | Retrieve client portfolio results |
| `GET /api/clients/{client_id}` | Retrieve an individual client portfolio |
| `GET /api/trades` | Retrieve executed trades |
| `GET /api/audit` | Retrieve agent audit messages |
| `GET /api/snapshots` | Retrieve portfolio snapshots |

The API supports bounded simulation requests, idempotency keys, and a process-level lock that prevents overlapping simulation runs.

### Frontend

The React and TypeScript dashboard communicates with FastAPI through HTTP requests.

It presents:

- Simulation status and summary.
- Portfolio performance metrics.
- Individual client portfolios.
- Executed trades.
- Daily portfolio snapshots.
- Agent audit messages.
- Compliance verification results.

Dashboard information is retrieved from persisted backend data.

## 9. Persistence and Deployment

### Database

SQLAlchemy manages persistence using SQLite.

The database stores:

- Simulation records and status.
- Client portfolio results.
- Executed trades.
- Agent audit records.
- Daily portfolio snapshots.
- Ledger events.
- Idempotency records.

Simulation computation takes place in memory. Completed results are persisted in a bulk database transaction. SQLite WAL mode supports the current single-node deployment.

### Docker Deployment

Docker Compose runs two primary services:

| Service | Responsibility |
|---|---|
| Backend | Runs FastAPI on port `8000`. |
| Frontend | Runs the React application through Nginx on port `8080`. |

Nginx serves the frontend and forwards `/api/` requests to the backend. A persistent Docker volume stores database data across container restarts.

## 10. Design Limitations

- Market data is synthetic and generated for simulation; it is not a live market feed.
- SQLite and the process-level simulation lock support a single-node deployment, not horizontal scaling.
- Ledger reconciliation verifies internal portfolio state and recorded transactions; it does not verify external brokerage or custody balances.
- Simulated performance metrics are not guarantees of future investment returns.

---

**Architecture Summary:** Yubi Aegis separates portfolio strategy, suitability evaluation, hard compliance enforcement, and trade execution. Immutable agent communication, execution-boundary revalidation, and independent ledger reconciliation provide a controlled and auditable portfolio management workflow.

