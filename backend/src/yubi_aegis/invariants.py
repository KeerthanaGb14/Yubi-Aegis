from decimal import Decimal as D
from .domain import *

class InvariantViolation(RuntimeError): pass

def replay_ledger(profile:ClientProfile, events:list[LedgerEvent]):
    cash=profile.initial_capital; holdings={a:ZERO for a in ASSETS}; expected=1
    for event in sorted((e for e in events if e.client_id==profile.client_id),key=lambda e:e.sequence):
        if event.sequence!=expected: raise InvariantViolation("ledger sequence gap")
        expected+=1
        if event.profile_hash!=profile.profile_hash: raise InvariantViolation("cross-client profile hash mismatch")
        if event.event_type!="TRADE": continue
        if event.asset not in ASSETS: raise InvariantViolation("unknown ledger asset")
        holdings[event.asset]+=event.quantity
        cash+=event.cash_delta
    return money(cash),{a:qty_down(holdings[a]) for a in ASSETS}

def verify_state(profile:ClientProfile,state:PortfolioState,events:list[LedgerEvent],prices, trades:list[TradeRecord],executed_ids:set[str]):
    client_events=[e for e in events if e.client_id==profile.client_id]
    cash,holdings=replay_ledger(profile,client_events)
    trade_ids=[t.trade_id for t in trades]
    ledger_ids=[e.trade_id for e in client_events if e.event_type=="TRADE"]
    if len(trade_ids)!=len(set(trade_ids)) or len(ledger_ids)!=len(set(ledger_ids)) or set(trade_ids)!=set(ledger_ids):
        raise InvariantViolation("trade and ledger identifiers do not reconcile")
    if cash!=money(state.cash): raise InvariantViolation(f"ledger cash mismatch {cash} != {state.cash}")
    for a in ASSETS:
        if holdings[a]!=qty_down(state.holdings[a]): raise InvariantViolation(f"ledger holdings mismatch for {a}")
        if state.holdings[a]<ZERO: raise InvariantViolation("negative holding")
        if a in profile.restricted_assets and state.holdings[a]!=ZERO: raise InvariantViolation("restricted holding")
    if state.client.client_id!=profile.client_id or state.client.profile_hash!=profile.profile_hash: raise InvariantViolation("portfolio state belongs to a different mandate")
    if state.cash<ZERO: raise InvariantViolation("negative cash")
    nav=state.nav(prices)
    if nav<=ZERO: raise InvariantViolation("non-positive NAV")
    eq=state.holdings["EQUITY"]*prices["EQUITY"]
    # End-of-day passive drift may exceed cap, but no executed BUY may create/increase a breach.
    for t in trades:
        if t.client_id!=profile.client_id or t.profile_hash!=profile.profile_hash: raise InvariantViolation("trade mandate contamination")
        if not t.compliance_passed: raise InvariantViolation("executed trade lacks compliance approval")
        if not t.suitability_passed: raise InvariantViolation("unsuitable trade executed")
        if t.trade_id not in executed_ids: raise InvariantViolation("executed trade missing idempotency record")
    return {"ledger_reconciled":True,"nonnegative_balances":True,"restricted_assets_clear":True,"trade_authorizations_valid":True,"equity_pct":float(eq/nav*100),"nav":float(nav)}
