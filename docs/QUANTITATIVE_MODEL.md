# Quantitative Model & Explicit Assumptions

## Universe and market path

The simulation universe is synthetic and contains three asset classes: `EQUITY`, `DEBT`, and `GOLD`. All initial prices are 100. A private Python `random.Random(seed)` produces reproducible daily simple returns. Baseline daily drifts and uniform noise bounds are:

| Asset | Drift | Noise interval |
|---|---:|---:|
| Equity | 0.025% | ±1.6% |
| Debt | 0.012% | ±0.2% |
| Gold | 0.010% | ±0.7% |

The stress path applies periodic deterministic shocks on days 90, 180, 270, 360, and 450: equity −10%, debt −1.2%, and gold +2.5%, followed by seeded daily variation. This is a transparent stress scenario, not a calibrated historical market model. A 504-day run is the explicit two-year trading-day assumption.

Prices are quantized to `0.0001` at the market boundary and floored above zero. No external cash flows, dividends, coupons, taxes, short positions, leverage, or derivatives are modeled.

## Client mandates

Three illustrative risk profiles are used: Conservative (maximum equity 30%), Moderate (60%), and Aggressive (85%). The sample target equity tilts are 18%, 38%, and 58%, respectively, bounded by each client's configured cap. A 5% cash reserve is retained in the sample profiles. Some sample clients prohibit gold to exercise mandate restrictions. These are sample policy assumptions, not Yubi-provided client mandates.

The remaining defensive allocation is divided between permitted debt and gold by inverse-volatility weights. Volatility inputs are illustrative annualized-style risk proxies (equity 18%, debt 4%, gold 12%); the denominator is floored at 1% to prevent unstable weights. No correlation matrix is estimated in this version.

## Accounting and execution costs

- Monetary values: `Decimal`, rounded to cents at cash/valuation boundaries.
- Market prices: `Decimal`, four decimal places.
- Quantities: six decimal places.
- BUY quantities: round down; SELL quantities: round up, capped by owned quantity.
- Each fill incurs a 0.10% fee and 0.10% slippage, both charged against cash proceeds or purchase cost.
- Buy sizing includes both cost components before proposal creation.
- No negative cash, negative holdings, restricted holdings, or duplicate executed trade IDs are permitted.

## Performance metrics

Daily simple return is `r_t = NAV_t / NAV_(t-1) - 1`. Annualized volatility is population standard deviation of daily returns multiplied by `sqrt(252)`. Sharpe is mean daily return divided by daily standard deviation, multiplied by `sqrt(252)`; risk-free rate is assumed zero. If daily variance is zero, Sharpe is `null`. Drawdown is `(running_peak_NAV - NAV) / running_peak_NAV`, where the peak is monotonic and updated after mark-to-market. There are no external flows, so returns are not flow-adjusted.

Metrics summarize this synthetic path only and must not be interpreted as expected returns, investment advice, alpha, or a live portfolio backtest.
