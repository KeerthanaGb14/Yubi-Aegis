from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *


class RiskManagementAgent:
    agent_id="risk-management"
    def assess(self, profile, snapshot, prices):
        nav=money(snapshot.cash+sum((snapshot.holdings[a]*prices[a] for a in ASSETS),ZERO)); eq=snapshot.holdings["EQUITY"]*prices["EQUITY"]
        return {"nav":nav,"equity_pct":(eq/nav*100 if nav else ZERO),"drawdown_pct":((snapshot.peak_nav-nav)/snapshot.peak_nav*100 if snapshot.peak_nav else ZERO)}
