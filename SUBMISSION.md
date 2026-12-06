# Problem Statement 5 — Autonomous Portfolio Management System

**Candidate Name:** [CANDIDATE FULL NAME]  
**Institution & Roll Identifier:** [COLLEGE | ROLL NUMBER]  
**GitHub Repository Link:** [REPOSITORY URL]  
**Target Commit Hash:** [FROZEN COMMIT SHA]

## 1. Problem Definition

The system manages 50 distinct client mandates across a simulated two-year horizon. Its primary objective is safe, continuous portfolio management: suitability must be respected and hard compliance constraints must be enforced at the point of execution. The assignment prioritizes correctness and invariants (35%), engineering rigor (25%), quantitative depth (20%), and architectural defense (20%).

## 2. Solution Approach with Use Case

A seeded market simulation supplies equity, debt, and gold prices. Client profiles define risk category, capital, horizon, equity ceiling, liquidity reserve, and restricted assets. Agents produce immutable recommendations and proposals. Suitability evaluates mandate fit; Compliance enforces binary restrictions; Execution independently revalidates both gates and applies atomic trades. Sell proposals are processed before buys. Completed results are bulk-persisted and independently reconciled from the persisted trade ledger.

## 3. User Interface Design

A responsive React/TypeScript dashboard presents persisted portfolio KPIs, client results, actual NAV snapshots, agent messages, executed trades, simulation controls, and explicit compliance status. FastAPI supplies all dashboard data; no dashboard KPI is a hardcoded sample value.

## 4. System Architecture & Technical Approach

The backend uses Python, FastAPI, Pydantic contracts, SQLAlchemy, and SQLite. Frozen dataclasses and read-only snapshots define agent boundaries. Monetary values use `Decimal`; prices are quantized to 0.0001, cash to cents, BUY quantities round down, and SELL quantities round up. Each fill includes a 0.10% fee and 0.10% slippage. Strategy uses mandate-limited equity exposure and inverse-volatility defensive weights with a 1% volatility floor. Daily simple returns, annualized volatility, zero-risk-free-rate Sharpe, and peak-to-trough drawdown are calculated from synthetic NAV paths.

## 5. Invariants, Concurrency & Edge Conditions

Tests target nonnegative cash/holdings, restricted assets, strict equity limits at execution, unique trade IDs, no execution without fresh suitability/compliance approval, client/profile hash isolation, and ledger-to-state reconciliation. Adversarial cases include forged approvals, duplicate IDs, non-finite/poisoned strategy weights, cross-client mandate swaps, liquidity freezes, and failed sells that must not fund dependent buys. API requests are bounded and idempotency-keyed; one simulation runs at a time per API process. SQLite writes are transactional after the in-memory simulation.

## 6. Empirical Benchmarks & Performance Metrics

Authoring-environment measurements and exact commands are recorded in `docs/VALIDATION.md`. They are synthetic simulation outputs, not investment-performance claims. Reproduce with `python -m yubi_aegis.cli --clients 50 --days 504` and add `--stress` for the stress path. Environment: Python 3.13.5; benchmark figures are local wall-clock observations and will vary by hardware. The two-year 504-day trading horizon is an explicit modeling assumption.

## 7. Trade-Off Analysis & Scalability Limits

In-memory orchestration keeps simulation state deterministic and avoids per-tick database overhead, while bulk SQLite persistence favors a simple, inspectable single-node deployment. At 10× scale, retained daily snapshots and agent messages dominate storage and write volume; partition by simulation/client, chunk inserts, archive immutable ledger segments, and move to a server database/event stream. SQLite deployment uses one worker and WAL; this is not a multi-node production architecture.

## 8. AI Assistance Audit Log

ChatGPT (GPT-6) assisted with implementation, debugging, test design, and documentation. Gemini assisted with the independent architecture and quantitative review; its valid recommendations were incorporated and tested where possible. A generated agent-message call initially supplied one extra positional argument to `AuditMonitoringAgent.message`; the first backend test run exposed the `TypeError`. The call was corrected to place the market regime in the immutable input payload, and the baseline/stress tests were rerun. Another generated defect attempted to insert a second simulation row rather than finalize the existing `RUNNING` record; API integration testing exposed the primary-key conflict, and persistence was changed to update the original row transactionally. Candidate must add any other AI/development tools actually used before submission.
