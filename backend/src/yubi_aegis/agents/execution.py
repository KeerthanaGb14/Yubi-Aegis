from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *


class ExecutionAgent:
    agent_id="execution"
    def execute(self, profile, state:PortfolioState, proposal:TradeProposal, supplied:Evaluation, compliance:ComplianceAgent, suitability_agent:SuitabilityAgent, prices, day, executed_ids, liquidity_frozen:bool=False):
        # Never trust a caller-supplied pass flag: independently re-evaluate at the execution boundary.
        if liquidity_frozen: raise PermissionError("execution halted by market liquidity freeze")
        if state.client.client_id!=profile.client_id or state.client.profile_hash!=profile.profile_hash:
            raise PermissionError("execution denied: portfolio state belongs to a different client mandate")
        snap=state.snapshot(); nav=state.nav(prices)
        suit=suitability_agent.evaluate(profile,proposal,snap,prices,nav)
        verified=compliance.evaluate(profile,proposal,snap,prices,day,executed_ids,suit)
        if not supplied.passed or supplied.proposal_hash!=digest(proposal) or not verified.passed:
            raise PermissionError("execution denied: approval invalid or policy checks failed: "+";".join(verified.reasons))
        gross=money(proposal.quantity*prices[proposal.asset]); fee=money(gross*D("0.001")); slippage=money(gross*D("0.001"))
        candidate_cash=state.cash
        candidate_holdings=dict(state.holdings)
        if proposal.side==Side.BUY:
            cash_delta=-(gross+fee+slippage); candidate_cash+=cash_delta; candidate_holdings[proposal.asset]+=proposal.quantity
        else:
            cash_delta=gross-fee-slippage; candidate_cash+=cash_delta; candidate_holdings[proposal.asset]-=proposal.quantity
        # Copy-on-write commit: no portfolio field changes until every candidate invariant passes.
        if candidate_cash<ZERO or any(candidate_holdings[a]<ZERO for a in ASSETS):
            raise ArithmeticError("negative balance after staged execution; portfolio unchanged")
        state.cash=candidate_cash; state.holdings=candidate_holdings
        executed_ids.add(proposal.trade_id)
        return TradeRecord(proposal.trade_id,profile.client_id,proposal.asset,proposal.side.value,proposal.quantity,prices[proposal.asset],gross,fee,slippage,cash_delta,day,profile.profile_hash,True,True)
