from __future__ import annotations
from decimal import Decimal as D
from time import perf_counter
from .domain import *
from .agents.core import *
from .invariants import verify_state, LedgerEvent, InvariantViolation

class SimulationEngine:
    def __init__(self,seed:int=20261205):
        self.seed=seed; self.profile_agent=ClientProfileAgent(); self.market=MarketIntelligenceAgent(seed); self.strategy=PortfolioStrategyAgent(); self.risk=RiskManagementAgent(); self.suitability=SuitabilityAgent(); self.compliance=ComplianceAgent(); self.execution=ExecutionAgent(); self.rebalance=RebalancingAgent(); self.audit=AuditMonitoringAgent(); self.reporting=AggregationReportingAgent()

    @staticmethod
    def sample_clients(count:int=50):
        profiles=("CONSERVATIVE","MODERATE","AGGRESSIVE"); caps={"CONSERVATIVE":D("30"),"MODERATE":D("60"),"AGGRESSIVE":D("85")}; clients=[]
        for i in range(count):
            risk=profiles[i%3]; restricted=frozenset({"GOLD"}) if i%11==0 else frozenset()
            clients.append(ClientProfile(f"YB-{i+1:04d}",f"Sample Client {i+1:02d}",risk,5,D(100000+(i%10)*25000),caps[risk],D("5"),restricted,30))
        return clients

    def run(self,num_clients=50,horizon_days=504,stress=False,client_profiles=None):
        if not 1<=num_clients<=1000: raise ValueError("num_clients must be 1..1000")
        if not 1<=horizon_days<=2520: raise ValueError("horizon_days must be 1..2520")
        profiles=list(client_profiles or self.sample_clients(num_clients))
        if len(profiles)!=num_clients: raise ValueError("profile count mismatch")
        if len({p.client_id for p in profiles})!=len(profiles): raise ValueError("duplicate client ids")
        started=perf_counter(); states={p.client_id:PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital) for p in profiles}
        executed_ids=set(); trades=[]; events=[]; messages=[]; snapshots=[]; client_results=[]; sequence_by_client={p.client_id:0 for p in profiles}; checks=0; rejects=[]; nav_history={p.client_id:[p.initial_capital] for p in profiles}; peaks={p.client_id:[p.initial_capital] for p in profiles}
        market_path=self.market.path(horizon_days,stress)
        vol={"EQUITY":D("0.18"),"DEBT":D("0.04"),"GOLD":D("0.12")}
        for day,market in enumerate(market_path,1):
            prices=market.prices
            for p in profiles:
                state=states[p.client_id]; state.day=day
                # Update monotonic peak after mark-to-market and before trade decisions.
                nav=state.nav(prices); state.peak_nav=max(state.peak_nav,nav)
                risk=self.risk.assess(p,state.snapshot(),prices)
                if day==1: messages.append(self.profile_agent.validate(p,day))
                messages.append(self.audit.message("market-intelligence",p,day,(prices,market.regime),"MARKET_SNAPSHOT_PUBLISHED","Seeded synthetic market snapshot published"))
                messages.append(self.audit.message("risk-management",p,day,(state.snapshot(),prices),"RISK_ASSESSED",f"Equity exposure {risk['equity_pct']:.4f}%; drawdown {risk['drawdown_pct']:.4f}%"))
                due=(day==1 or day%21==0 or risk["equity_pct"]>p.equity_cap_pct-D("1") or risk["drawdown_pct"]>=D("12"))
                if due:
                    snap=state.snapshot(); target=self.strategy.decide(p,snap,prices,vol,day)
                    messages.append(self.audit.message("portfolio-strategy",p,day,(snap,target.weights),"TARGETS_EMITTED" if target.weights else "NO_TARGETS",target.rationale))
                    sells,buys=self.rebalance.proposals(p,snap,prices,target,day,len(trades))
                    messages.append(self.audit.message("rebalancing",p,day,(snap,target.weights),"ORDERS_PROPOSED",f"{len(sells)} sells and {len(buys)} buys generated"))
                    # Sell-first: only committed sells release cash for subsequent buy validation.
                    for proposal in sells:
                        current=state.snapshot(); nav_now=state.nav(prices); suit=self.suitability.evaluate(p,proposal,current,prices,nav_now); messages.append(self.audit.message("suitability",p,day,proposal,"SUITABLE" if suit.passed else "UNSUITABLE", ";".join(suit.reasons) or "Mandate suitability passed")); ev=self.compliance.evaluate(p,proposal,current,prices,day,executed_ids,suit); messages.append(self.audit.message("compliance",p,day,(proposal,suit),"APPROVED" if ev.passed else "REJECTED", ";".join(ev.reasons) or "Hard policy checks passed"))
                        if not ev.passed: rejects.append({"trade_id":proposal.trade_id,"client_id":p.client_id,"reasons":list(ev.reasons)}); continue
                        try:
                            tr=self.execution.execute(p,state,proposal,ev,self.compliance,self.suitability,prices,day,executed_ids)
                            trades.append(tr); messages.append(self.audit.message("execution",p,day,tr,"EXECUTED","Atomic trade committed with fee and slippage")); sequence_by_client[p.client_id]+=1; events.append(LedgerEvent(sequence_by_client[p.client_id],"TRADE",p.client_id,day,tr.trade_id,tr.asset,-tr.quantity,tr.net_cash_flow,p.profile_hash))
                        except (PermissionError,ArithmeticError) as exc: rejects.append({"trade_id":proposal.trade_id,"client_id":p.client_id,"reasons":[str(exc)]})
                    for proposal in buys:
                        current=state.snapshot(); nav_now=state.nav(prices); suit=self.suitability.evaluate(p,proposal,current,prices,nav_now); messages.append(self.audit.message("suitability",p,day,proposal,"SUITABLE" if suit.passed else "UNSUITABLE", ";".join(suit.reasons) or "Mandate suitability passed")); ev=self.compliance.evaluate(p,proposal,current,prices,day,executed_ids,suit); messages.append(self.audit.message("compliance",p,day,(proposal,suit),"APPROVED" if ev.passed else "REJECTED", ";".join(ev.reasons) or "Hard policy checks passed"))
                        if not ev.passed: rejects.append({"trade_id":proposal.trade_id,"client_id":p.client_id,"reasons":list(ev.reasons)}); continue
                        try:
                            tr=self.execution.execute(p,state,proposal,ev,self.compliance,self.suitability,prices,day,executed_ids)
                            trades.append(tr); messages.append(self.audit.message("execution",p,day,tr,"EXECUTED","Atomic trade committed with fee and slippage")); sequence_by_client[p.client_id]+=1; events.append(LedgerEvent(sequence_by_client[p.client_id],"TRADE",p.client_id,day,tr.trade_id,tr.asset,tr.quantity,tr.net_cash_flow,p.profile_hash))
                        except (PermissionError,ArithmeticError) as exc: rejects.append({"trade_id":proposal.trade_id,"client_id":p.client_id,"reasons":[str(exc)]})
                state.peak_nav=max(state.peak_nav,state.nav(prices))
                verified=verify_state(p,state,events,prices,[t for t in trades if t.client_id==p.client_id],executed_ids); checks+=1
                nav_history[p.client_id].append(state.nav(prices)); peaks[p.client_id].append(state.peak_nav)
                snapshots.append({"client_id":p.client_id,"day":day,"cash":str(money(state.cash)),"nav":str(state.nav(prices)),"equity_pct":verified["equity_pct"],"debt_units":str(state.holdings["DEBT"]),"gold_units":str(state.holdings["GOLD"]),"equity_units":str(state.holdings["EQUITY"])})
        for p in profiles:
            s=states[p.client_id]; prices=market_path[-1].prices; metrics=self.reporting.metrics(nav_history[p.client_id],peaks[p.client_id]); client_results.append({"client_id":p.client_id,"name":p.name,"risk_profile":p.risk_profile,"nav":float(s.nav(prices)),"cash":float(s.cash),"holdings":{a:float(s.holdings[a]) for a in ASSETS},"equity_cap_pct":float(p.equity_cap_pct),"equity_pct":float(s.holdings["EQUITY"]*prices["EQUITY"]/s.nav(prices)*100),"profile_hash":p.profile_hash,"initial_capital":float(p.initial_capital),"restricted_assets":sorted(p.restricted_assets),**metrics})
            messages.append(self.audit.message("aggregation-reporting",p,horizon_days,metrics,"REPORT_GENERATED","Client performance metrics aggregated"))
        elapsed=perf_counter()-started
        return {"seed":self.seed,"status":"COMPLETED_VERIFIED","num_clients":len(profiles),"horizon_days":horizon_days,"stress":stress,"runtime_seconds":elapsed,"prices":{a:str(v) for a,v in market_path[-1].prices.items()},"clients":client_results,"trades":[{**t.__dict__} if hasattr(t,'__dict__') else {k:getattr(t,k) for k in t.__slots__} for t in trades],"audit_messages":[{k:getattr(m,k) for k in m.__slots__} for m in messages],"ledger_events":[{k:getattr(e,k) for k in e.__slots__} for e in events],"daily_snapshots":snapshots,"rejections":rejects,"invariant_checks":checks,"invariant_status":"PASSED","compliance_breaches":sum(1 for t in trades if not t.compliance_passed),"unsuitable_executed_trades":sum(1 for t in trades if not t.suitability_passed),"trade_count":len(trades),"rejected_count":len(rejects),"metrics":{"aggregate_nav":sum(c["nav"] for c in client_results),"average_return_pct":sum(c["total_return_pct"] for c in client_results)/len(client_results),"max_drawdown_pct":max(c["max_drawdown_pct"] for c in client_results),"average_volatility_pct":sum(c["annualized_volatility_pct"] for c in client_results)/len(client_results)}}
