from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *


@dataclass(frozen=True, slots=True)
class TargetDecision:
    weights: Mapping[str, D]
    rationale: str

class PortfolioStrategyAgent:
    agent_id="portfolio-strategy"
    def decide(self, profile:ClientProfile, snapshot:PortfolioSnapshot, prices:Mapping[str,D], vol:Mapping[str,D], day:int)->TargetDecision:
        cap=min(profile.equity_cap_pct,RISK_CAPS[profile.risk_profile]); cash_floor=profile.min_cash_pct
        # Risk-aware inverse-vol allocation with a volatility floor; target weights are long-only.
        permitted=[a for a in ASSETS if a not in profile.restricted_assets]
        inv={a:D(1)/max(vol.get(a,D("0.01")),D("0.01")) for a in permitted}
        equity=min(cap, D("18") if profile.risk_profile=="CONSERVATIVE" else D("38") if profile.risk_profile=="MODERATE" else D("58")) if "EQUITY" in permitted else ZERO
        defensive=[a for a in ("DEBT","GOLD") if a in permitted]
        defensive_budget=max(ZERO,D("100")-cash_floor-equity)
        defensive_total=sum((inv[a] for a in defensive),ZERO)
        weights={a:ZERO for a in ASSETS}; weights["EQUITY"]=equity
        for asset in defensive:
            weights[asset]=defensive_budget*inv[asset]/defensive_total if defensive_total else ZERO
        # Any allocation excluded by restrictions remains in cash.
        return TargetDecision(MappingProxyType(weights),"Mandate-constrained allocation; volatility floor 1% and cash reserve retained")
