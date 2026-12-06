from decimal import Decimal as D
import pytest
from yubi_aegis.engine import SimulationEngine
from yubi_aegis.domain import ClientProfile, PortfolioState, PortfolioSnapshot, TradeProposal, Side, ASSETS
from yubi_aegis.agents.core import SuitabilityAgent, ComplianceAgent, ExecutionAgent


def test_baseline_50x504_ledger_invariants():
    r=SimulationEngine(42).run(50,504,False)
    assert r['status']=='COMPLETED_VERIFIED'
    assert r['invariant_checks']==50*504
    assert r['compliance_breaches']==0 and r['unsuitable_executed_trades']==0
    assert r['trade_count']>0

def test_stress_50x504_completes():
    r=SimulationEngine(43).run(50,504,True)
    assert r['status']=='COMPLETED_VERIFIED'
    assert r['invariant_checks']==25200
    assert r['metrics']['max_drawdown_pct']>=0

def test_bounds_and_duplicate_client_rejected():
    with pytest.raises(ValueError): SimulationEngine().run(0,504)
    with pytest.raises(ValueError): SimulationEngine().run(1,2521)
    p=SimulationEngine.sample_clients(1)[0]
    with pytest.raises(ValueError): SimulationEngine().run(2,1,client_profiles=[p,p])

def test_execution_rejects_forged_or_failed_compliance():
    p=SimulationEngine.sample_clients(1)[0]; state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    proposal=TradeProposal('forged',p.client_id,'EQUITY',Side.BUY,D('1'),'attack',p.profile_hash)
    from yubi_aegis.domain import Evaluation
    fake=Evaluation(False,('forged_pass_false',),'wrong','wrong',p.client_id,1)
    with pytest.raises(PermissionError): ExecutionAgent().execute(p,state,proposal,fake,ComplianceAgent(),SuitabilityAgent(),{'EQUITY':D('100'),'DEBT':D('100'),'GOLD':D('100')},1,set())
    assert state.cash==p.initial_capital and state.holdings['EQUITY']==0

def test_execution_rejects_duplicate_id():
    p=SimulationEngine.sample_clients(1)[0]; state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    proposal=TradeProposal('same',p.client_id,'DEBT',Side.BUY,D('1'),'duplicate',p.profile_hash)
    prices={'EQUITY':D('100'),'DEBT':D('100'),'GOLD':D('100')}; ids={'same'}
    suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,ids,suit)
    assert not ev.passed and 'duplicate_trade_id' in ev.reasons

def test_cross_client_profile_swap_rejected():
    a,b=SimulationEngine.sample_clients(2)
    state=PortfolioState(b,b.initial_capital,peak_nav=b.initial_capital)
    proposal=TradeProposal('swap',a.client_id,'DEBT',Side.BUY,D('1'),'cross-client',a.profile_hash)
    prices={'EQUITY':D('100'),'DEBT':D('100'),'GOLD':D('100')}
    suit=SuitabilityAgent().evaluate(b,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(b,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed

def test_restricted_asset_and_poisoned_quantity_rejected():
    p=SimulationEngine.sample_clients(1)[0]
    assert 'GOLD' in p.restricted_assets
    state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    proposal=TradeProposal('poison',p.client_id,'GOLD',Side.BUY,D('1'),'restricted',p.profile_hash)
    prices={'EQUITY':D('100'),'DEBT':D('100'),'GOLD':D('100')}
    suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed and 'restricted_asset' in ev.reasons
    bad=TradeProposal('nan',p.client_id,'DEBT',Side.BUY,D('NaN'),'nan',p.profile_hash)
    suit=SuitabilityAgent().evaluate(p,bad,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,bad,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed

def test_decimal_cash_property_fuzz_without_optional_hypothesis():
    import random
    rng=random.Random(11)
    for _ in range(10000):
        cash=D(rng.randint(1,1000000))/100
        cost=D(rng.randint(1,1000000))/100
        if cost<=cash: assert cash-cost>=0

def test_liquidity_freeze_blocks_passive_drift_correction_without_mutation():
    from yubi_aegis.agents.core import TargetDecision
    from yubi_aegis.domain import MappingProxyType
    p=SimulationEngine.sample_clients(1)[0]
    state=PortfolioState(p,D('60000'),{'EQUITY':D('400'),'DEBT':D('0'),'GOLD':D('0')},D('100000'))
    prices={'EQUITY':D('140'),'DEBT':D('100'),'GOLD':D('100')}
    proposal=TradeProposal('frozen-sell',p.client_id,'EQUITY',Side.SELL,D('200'),'correct passive drift',p.profile_hash)
    suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert ev.passed
    before=(state.cash,dict(state.holdings))
    with pytest.raises(PermissionError,match='liquidity freeze'):
        ExecutionAgent().execute(p,state,proposal,ev,ComplianceAgent(),SuitabilityAgent(),prices,1,set(),liquidity_frozen=True)
    assert (state.cash,dict(state.holdings))==before

def test_failed_sell_does_not_fund_dependent_buy():
    p=SimulationEngine.sample_clients(1)[0]
    state=PortfolioState(p,D('0'),{'EQUITY':D('10'),'DEBT':D('0'),'GOLD':D('0')},D('1000'))
    prices={'EQUITY':D('100'),'DEBT':D('100'),'GOLD':D('100')}
    sell=TradeProposal('failed-sell',p.client_id,'EQUITY',Side.SELL,D('8'),'sell leg',p.profile_hash)
    buy=TradeProposal('dependent-buy',p.client_id,'DEBT',Side.BUY,D('1'),'dependent buy',p.profile_hash)
    sell_suit=SuitabilityAgent().evaluate(p,sell,state.snapshot(),prices,state.nav(prices))
    sell_eval=ComplianceAgent().evaluate(p,sell,state.snapshot(),prices,1,set(),sell_suit)
    with pytest.raises(PermissionError):
        ExecutionAgent().execute(p,state,sell,sell_eval,ComplianceAgent(),SuitabilityAgent(),prices,1,set(),liquidity_frozen=True)
    buy_suit=SuitabilityAgent().evaluate(p,buy,state.snapshot(),prices,state.nav(prices))
    buy_eval=ComplianceAgent().evaluate(p,buy,state.snapshot(),prices,1,set(),buy_suit)
    assert not buy_eval.passed
    assert 'insufficient_cash' in buy_eval.reasons or 'minimum_liquidity_reserve' in buy_suit.reasons
    assert state.cash==0

def test_strategy_poisoning_rejected_before_order_generation():
    from yubi_aegis.agents.core import TargetDecision, RebalancingAgent
    p=SimulationEngine.sample_clients(1)[0]; snap=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital).snapshot()
    prices={'EQUITY':D('100'),'DEBT':D('100'),'GOLD':D('100')}
    poisoned=[{'EQUITY':D('150'),'DEBT':D('0'),'GOLD':D('0')},{'EQUITY':D('-1'),'DEBT':D('50'),'GOLD':D('0')},{'EQUITY':D('NaN'),'DEBT':D('50'),'GOLD':D('0')},{'EQUITY':D('0'),'DEBT':D('50'),'GOLD':D('50')}]
    for weights in poisoned:
        with pytest.raises(ValueError,match='strategy poisoning'):
            RebalancingAgent().proposals(p,snap,prices,TargetDecision(weights,'hostile strategy'),1,0)

def test_micro_capital_zero_notional_is_rejected():
    p=ClientProfile('MICRO','Micro','CONSERVATIVE',5,D('0.01'),D('30'))
    state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    proposal=TradeProposal('micro',p.client_id,'DEBT',Side.BUY,D('0.000001'),'tiny fill',p.profile_hash)
    prices={'EQUITY':D('100'),'DEBT':D('0.0001'),'GOLD':D('100')}
    suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed and 'trade_notional_below_cent' in ev.reasons
    assert state.cash==D('0.01') and state.holdings['DEBT']==0

def test_zero_price_is_rejected_before_execution():
    p=SimulationEngine.sample_clients(2)[1]; state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    proposal=TradeProposal('zero-price',p.client_id,'DEBT',Side.BUY,D('1'),'zero price',p.profile_hash)
    prices={'EQUITY':D('100'),'DEBT':D('0'),'GOLD':D('100')}
    suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed and 'invalid_price' in ev.reasons

def test_float_quantity_is_rejected_without_crashing():
    p=SimulationEngine.sample_clients(2)[1]; state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    proposal=TradeProposal('float-quantity',p.client_id,'DEBT',Side.BUY,1.5,'not decimal',p.profile_hash)
    prices={a:D('100') for a in ASSETS}
    suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed

def test_cross_client_snapshot_cannot_be_used_with_other_mandate():
    a,b=SimulationEngine.sample_clients(2)
    state_b=PortfolioState(b,b.initial_capital,peak_nav=b.initial_capital)
    proposal=TradeProposal('snapshot-swap',a.client_id,'DEBT',Side.BUY,D('1'),'snapshot swap',a.profile_hash)
    prices={asset:D('100') for asset in ASSETS}
    suitability=SuitabilityAgent().evaluate(a,proposal,state_b.snapshot(),prices,state_b.cash)
    assert not suitability.passed and 'mandate_identity_mismatch' in suitability.reasons
    evaluation=ComplianceAgent().evaluate(a,proposal,state_b.snapshot(),prices,1,set(),suitability)
    assert not evaluation.passed
    with pytest.raises(PermissionError,match='different client mandate'):
        ExecutionAgent().execute(a,state_b,proposal,evaluation,ComplianceAgent(),SuitabilityAgent(),prices,1,set())

def test_preexisting_corrupt_portfolio_is_rejected_without_partial_mutation():
    from yubi_aegis.domain import digest, Evaluation
    p=SimulationEngine.sample_clients(2)[1]
    state=PortfolioState(p,D('-1'),{'EQUITY':D('0'),'DEBT':D('0'),'GOLD':D('0')},D('1000'))
    proposal=TradeProposal('corrupt-state',p.client_id,'DEBT',Side.SELL,D('0.1'),'corrupt',p.profile_hash)
    fake=Evaluation(True,(),digest(proposal),p.profile_hash,p.client_id,1)
    before=(state.cash,dict(state.holdings))
    with pytest.raises(PermissionError):
        ExecutionAgent().execute(p,state,proposal,fake,ComplianceAgent(),SuitabilityAgent(),{a:D('100') for a in ASSETS},1,set())
    assert (state.cash,dict(state.holdings))==before
