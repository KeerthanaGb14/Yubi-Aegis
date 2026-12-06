from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *


class SuitabilityAgent:
    agent_id="suitability"
    def evaluate(self, profile:ClientProfile, proposal:TradeProposal, snapshot:PortfolioSnapshot, prices:Mapping[str,D], nav:D)->Evaluation:
        reasons=[]
        if not isinstance(proposal.quantity,D) or not proposal.quantity.is_finite() or proposal.quantity<=ZERO: reasons.append("invalid_or_non_finite_quantity")
        if proposal.client_id!=profile.client_id or proposal.profile_hash!=profile.profile_hash or snapshot.client_id!=profile.client_id: reasons.append("mandate_identity_mismatch")
        if proposal.asset in profile.restricted_assets: reasons.append("restricted_by_mandate")
        if proposal.asset=="EQUITY" and profile.risk_profile=="CONSERVATIVE" and proposal.side==Side.BUY and profile.horizon_years<2: reasons.append("equity_unsuitable_for_short_conservative_mandate")
        if proposal.side==Side.BUY and isinstance(proposal.quantity,D) and proposal.quantity.is_finite() and proposal.asset in prices:
            reserve=nav*profile.min_cash_pct/100
            cost=proposal.quantity*prices[proposal.asset]*D("1.002")
            if snapshot.cash-cost<reserve: reasons.append("minimum_liquidity_reserve")
        return Evaluation(not reasons,tuple(reasons),digest(proposal),profile.profile_hash,profile.client_id,snapshot.day)
