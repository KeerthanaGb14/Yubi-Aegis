from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *


class ComplianceAgent:
    agent_id="compliance"
    def evaluate(self, profile, proposal, snapshot, prices, day, executed_ids, suitability:Evaluation|None=None)->Evaluation:
        reasons=[]
        if suitability is None or not suitability.passed: reasons.append("suitability_not_passed")
        if proposal.side not in (Side.BUY,Side.SELL): reasons.append("invalid_side")
        if not isinstance(proposal.trade_id,str) or not proposal.trade_id.strip(): reasons.append("invalid_trade_id")
        if proposal.client_id!=profile.client_id or proposal.profile_hash!=profile.profile_hash or snapshot.client_id!=profile.client_id: reasons.append("client_or_profile_mismatch")
        if proposal.asset not in ASSETS: reasons.append("unknown_asset")
        if not isinstance(proposal.quantity,D) or not proposal.quantity.is_finite() or proposal.quantity<=ZERO: reasons.append("non_positive_or_non_finite_quantity")
        if proposal.trade_id in executed_ids: reasons.append("duplicate_trade_id")
        if proposal.asset in profile.restricted_assets: reasons.append("restricted_asset")
        if snapshot.cash<ZERO: reasons.append("preexisting_negative_cash")
        if any(snapshot.holdings.get(a,ZERO)<ZERO for a in ASSETS): reasons.append("preexisting_negative_holding")
        if proposal.asset in ASSETS:
            if proposal.asset not in prices or not isinstance(prices[proposal.asset],D) or not prices[proposal.asset].is_finite() or prices[proposal.asset]<=ZERO:
                reasons.append("invalid_price")
            elif isinstance(proposal.quantity,D) and proposal.quantity.is_finite():
                nav=money(snapshot.cash+sum((snapshot.holdings[a]*prices[a] for a in ASSETS),ZERO))
                gross=money(proposal.quantity*prices[proposal.asset]); fee=money(gross*D("0.001")); slip=money(gross*D("0.001"))
                if gross<=ZERO: reasons.append("trade_notional_below_cent")
                if proposal.side==Side.SELL and proposal.quantity>snapshot.holdings[proposal.asset]: reasons.append("oversell")
                if proposal.side==Side.BUY and gross+fee+slip>snapshot.cash: reasons.append("insufficient_cash")
                # Enforce the hard equity ceiling after every trade, including a debt/gold sale
                # that could shrink the denominator and passively increase equity concentration.
                equity_before=snapshot.holdings["EQUITY"]*prices["EQUITY"]
                equity_after=equity_before+(gross if proposal.asset=="EQUITY" and proposal.side==Side.BUY else -gross if proposal.asset=="EQUITY" else ZERO)
                nav_after=nav-fee-slip
                if nav_after<=ZERO or equity_after>profile.equity_cap_pct/100*nav_after: reasons.append("equity_ceiling")
        return Evaluation(not reasons,tuple(dict.fromkeys(reasons)),digest(proposal),profile.profile_hash,profile.client_id,day)
