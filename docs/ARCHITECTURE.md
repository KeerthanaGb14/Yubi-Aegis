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

| Agent | Responsibility | Output |
|---|---|---|
| Client Profile | Validate and identify immutable mandate | Profile acceptance message |
| Market Intelligence | Seeded equity/debt/gold price path and stress regime | Immutable market snapshot |
| Portfolio Strategy | Mandate-limited allocation with volatility floor | Target weights and rationale |
| Risk Management | NAV, equity exposure, drawdown assessment | Risk decision |
| Suitability | Risk profile, horizon, restrictions, cash reserve | Independent suitability evaluation |
| Compliance | Binary restrictions, identity, quantities, duplicate IDs, cash and exposure ceiling | Hard pass/fail evaluation |
| Rebalancing | Drift/periodic trigger; sell-first proposal ordering | Immutable trade proposals |
| Execution | Revalidate suitability and compliance, atomically apply one fill | Trade record and ledger event |
| Audit/Monitoring/Aggregation | Immutable message stream, reconciliation, performance summaries | Audit records and metrics |

## Execution trust boundary

1. Rebalancing creates sell and buy proposals from a read-only snapshot.
2. Sells are evaluated and processed first. A failed sell never creates spendable cash.
3. Suitability evaluates mandate fit separately from hard compliance.
4. Compliance evaluates the current snapshot and rejects restricted assets, identity/profile mismatch, invalid/non-finite quantity, duplicate ID, oversell, insufficient cash, and post-trade equity ceiling violations.
5. Execution does not trust the caller's `passed` flag. It recomputes suitability and compliance against the current state immediately before mutation.
6. A successful fill applies Decimal cash and holdings deltas, costs, and a unique trade ID. No other agent can write portfolio state.

## Independent invariant verification

During simulation, each client/day is reconciled against a replay of that client's in-memory trade ledger. After the run, the system bulk-persists the trades, agent messages, snapshots, and ledger events. Before committing the transaction and changing status to `COMPLETED_VERIFIED`, it reads the persisted ledger rows back, checks contiguous per-client sequence numbers and immutable profile hashes, reconstructs cash and each asset quantity from initial capital, and compares the reconstruction to the persisted final client result. A mismatch rolls back the result transaction; the API records `FAILED_INVARIANT_BREACH`.

The replay checks cash and holdings. It is not a proof of suitability for all real-world instruments, market microstructure, or external custody balances.

## Persistence and concurrency

Simulation computation is in memory. Persistence is performed after the simulation through SQLAlchemy bulk inserts in one transaction. SQLite uses WAL, foreign-key enforcement, a 5-second busy timeout, and a single Uvicorn worker. Composite indexes cover `(simulation_id, client_id, day)` and the ledger's per-client sequence. A process-level lock rejects overlapping simulation runs with HTTP 409; idempotency keys protect retries. This design is single-process/single-node, not horizontally distributed.

## Failure statuses

- `UNEXECUTED`: no completed verified simulation exists.
- `RUNNING`: request accepted and simulation is in progress.
- `COMPLETED_VERIFIED`: execution and persisted ledger replay completed.
- `FAILED_INVARIANT_BREACH`: an exception or reconciliation failure prevented successful verification.

The compliance endpoint returns `UNEXECUTED` and null breach counts before a verified run; it never treats an empty database as a zero-breach result.
