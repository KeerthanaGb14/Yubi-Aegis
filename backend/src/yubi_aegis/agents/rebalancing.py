from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *


class RebalancingAgent:
    agent_id="rebalancing"
    def proposals(self, profile, snapshot, prices, target:TargetDecision, day, counter:int):
        if snapshot.client_id!=profile.client_id:
            raise ValueError("rebalancing snapshot belongs to a different client")
        weights={a:target.weights.get(a,ZERO) for a in ASSETS}
        if any(not isinstance(w,D) or not w.is_finite() or w<ZERO or w>D("100") for w in weights.values()):
            raise ValueError("strategy poisoning: weights must be finite long-only percentages")
        if sum(weights.values(),ZERO)>D("100") or weights["EQUITY"]>profile.equity_cap_pct:
            raise ValueError("strategy poisoning: allocation exceeds total or equity mandate ceiling")
        if any(weights[a]!=ZERO for a in profile.restricted_assets):
            raise ValueError("strategy poisoning: restricted asset has non-zero target weight")
        nav=money(snapshot.cash+sum((snapshot.holdings[a]*prices[a] for a in ASSETS),ZERO)); sells=[]; buys=[]
        if nav<=ZERO:return sells,buys
        for asset in ASSETS:
            if asset in profile.restricted_assets: continue
            current=snapshot.holdings[asset]*prices[asset]; target_value=nav*target.weights[asset]/100; delta=target_value-current
            if abs(delta)<max(D("50"),nav*D("0.003")):continue
            if delta<0:
                q=qty_up(min(snapshot.holdings[asset],abs(delta)/prices[asset]))
                if q>snapshot.holdings[asset]:q=snapshot.holdings[asset]
                if q>0:sells.append(TradeProposal(f"{profile.client_id}-{day}-{counter+len(sells)+1}",profile.client_id,asset,Side.SELL,q,"Reduce allocation drift",profile.profile_hash))
            else:
                # Budget after all known transaction costs, quantity rounded down.
                q=qty_down(delta/(prices[asset]*D("1.002")))
                if q>0:buys.append(TradeProposal(f"{profile.client_id}-{day}-{counter+len(sells)+len(buys)+1}",profile.client_id,asset,Side.BUY,q,"Move toward mandate target",profile.profile_hash))
        return sells,buys
