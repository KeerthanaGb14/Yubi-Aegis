from decimal import Decimal as D
from dataclasses import replace
import pytest
from yubi_aegis.domain import ClientProfile, PortfolioState, TradeProposal, Side, LedgerEvent, ASSETS, ZERO
from yubi_aegis.engine import SimulationEngine
from yubi_aegis.agents.core import (MarketIntelligenceAgent, PortfolioStrategyAgent, RiskManagementAgent,
    SuitabilityAgent, ComplianceAgent, RebalancingAgent, TargetDecision)
from yubi_aegis.invariants import replay_ledger, InvariantViolation

@pytest.mark.parametrize('risk,cap',[('CONSERVATIVE','30'),('MODERATE','60'),('AGGRESSIVE','85')])
def test_profile_risk_caps_are_frozen(risk,cap):
    p=ClientProfile('C1','Client',risk,5,D('10000'),D(cap))
    assert p.equity_cap_pct==D(cap)
    with pytest.raises((AttributeError,TypeError)):
        p.equity_cap_pct=D('90')

@pytest.mark.parametrize('risk,cap', [('CONSERVATIVE','31'),('MODERATE','61'),('AGGRESSIVE','86')])
def test_profile_rejects_caps_above_risk_ceiling(risk,cap):
    with pytest.raises(ValueError): ClientProfile('C1','Client',risk,5,D('10000'),D(cap))

@pytest.mark.parametrize('capital',[D('0'),D('-1'),D('-100.01')])
def test_profile_rejects_nonpositive_capital(capital):
    with pytest.raises(ValueError): ClientProfile('C1','Client','MODERATE',5,capital,D('50'))

@pytest.mark.parametrize('seed',[1,7,20261205])
def test_market_path_is_deterministic_for_same_seed(seed):
    a=MarketIntelligenceAgent(seed).path(30,False)
    b=MarketIntelligenceAgent(seed).path(30,False)
    assert [dict(x.prices) for x in a]==[dict(x.prices) for x in b]

def test_different_market_seeds_change_path():
    a=MarketIntelligenceAgent(1).path(30,False)
    b=MarketIntelligenceAgent(2).path(30,False)
    assert [dict(x.prices) for x in a]!=[dict(x.prices) for x in b]

def test_market_prices_stay_positive_and_quantized():
    path=MarketIntelligenceAgent(4).path(504,True)
    for snap in path:
        for price in snap.prices.values():
            assert price>0 and price==price.quantize(D('0.0001'))

@pytest.mark.parametrize('idx',[0,1,2,3,4,5,6,7,8])
def test_strategy_outputs_long_only_feasible_weights(idx):
    p=SimulationEngine.sample_clients(9)[idx]
    state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    target=PortfolioStrategyAgent().decide(p,state.snapshot(),{'EQUITY':D('100'),'DEBT':D('100'),'GOLD':D('100')},{'EQUITY':D('.18'),'DEBT':D('.04'),'GOLD':D('.12')},1)
    assert all(D(0)<=target.weights[a]<=D(100) for a in ASSETS)
    assert sum(target.weights.values(),D(0))<=D(100)
    assert target.weights['EQUITY']<=p.equity_cap_pct
    assert all(target.weights[a]==0 for a in p.restricted_assets)

@pytest.mark.parametrize('risk',["CONSERVATIVE","MODERATE","AGGRESSIVE"])
def test_risk_assessment_returns_nav_and_exposure(risk):
    cap={'CONSERVATIVE':D('30'),'MODERATE':D('60'),'AGGRESSIVE':D('85')}[risk]
    p=ClientProfile('R1','Risk',risk,5,D('1000'),cap)
    state=PortfolioState(p,D('500'),{'EQUITY':D('5'),'DEBT':D('0'),'GOLD':D('0')},D('1000'))
    out=RiskManagementAgent().assess(p,state.snapshot(),{'EQUITY':D('100'),'DEBT':D('100'),'GOLD':D('100')})
    assert out['nav']==D('1000') and out['equity_pct']==D('50') and out['drawdown_pct']==D('0')

@pytest.mark.parametrize('asset',["EQUITY","DEBT","GOLD"])
def test_restricted_assets_are_rejected_by_compliance(asset):
    p=ClientProfile('R2','Restricted','MODERATE',5,D('10000'),D('60'),restricted_assets=frozenset({asset}))
    state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    proposal=TradeProposal('restricted-'+asset,p.client_id,asset,Side.BUY,D('1'),'test',p.profile_hash)
    prices={a:D('100') for a in ASSETS}; suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed and 'restricted_asset' in ev.reasons

def test_compliance_rejects_oversell():
    p=SimulationEngine.sample_clients(2)[1]; state=PortfolioState(p,D('0'),{'EQUITY':D('1'),'DEBT':D('0'),'GOLD':D('0')},D('100'))
    proposal=TradeProposal('oversell',p.client_id,'EQUITY',Side.SELL,D('2'),'oversell',p.profile_hash)
    prices={a:D('100') for a in ASSETS}; suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed and 'oversell' in ev.reasons

def test_compliance_rejects_insufficient_cash():
    p=SimulationEngine.sample_clients(2)[1]; state=PortfolioState(p,D('0'),peak_nav=D('1000'))
    proposal=TradeProposal('no-cash',p.client_id,'DEBT',Side.BUY,D('100'),'cash',p.profile_hash)
    prices={a:D('100') for a in ASSETS}; suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,D('1000'))
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed and 'insufficient_cash' in ev.reasons

def test_compliance_rejects_equity_ceiling_on_buy():
    p=SimulationEngine.sample_clients(1)[0]; state=PortfolioState(p,D('100000'),peak_nav=D('100000'))
    proposal=TradeProposal('over-cap',p.client_id,'EQUITY',Side.BUY,D('400'),'cap',p.profile_hash)
    prices={a:D('100') for a in ASSETS}; suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed and 'equity_ceiling' in ev.reasons

def test_compliance_rejects_debt_sale_that_causes_equity_cap_breach():
    p=SimulationEngine.sample_clients(1)[0]
    state=PortfolioState(p,D('0'),{'EQUITY':D('300'),'DEBT':D('700'),'GOLD':D('0')},D('100000'))
    proposal=TradeProposal('sell-debt',p.client_id,'DEBT',Side.SELL,D('100'),'denominator shrink',p.profile_hash)
    prices={a:D('100') for a in ASSETS}; suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.nav(prices))
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed and 'equity_ceiling' in ev.reasons

@pytest.mark.parametrize('asset',["EQUITY","DEBT","GOLD"])
def test_ledger_replay_reconstructs_trade_quantities(asset):
    p=SimulationEngine.sample_clients(2)[1]
    event=LedgerEvent(1,'TRADE',p.client_id,1,'T1',asset,D('1.250000'),D('-100.20'),p.profile_hash)
    cash,holdings=replay_ledger(p,[event])
    assert cash==p.initial_capital-D('100.20')
    assert holdings[asset]==D('1.250000')

def test_ledger_replay_rejects_sequence_gap():
    p=SimulationEngine.sample_clients(1)[0]
    event=LedgerEvent(2,'TRADE',p.client_id,1,'T2','DEBT',D('1'),D('-100'),p.profile_hash)
    with pytest.raises(InvariantViolation,match='sequence gap'): replay_ledger(p,[event])

def test_ledger_replay_rejects_profile_hash_contamination():
    p=SimulationEngine.sample_clients(1)[0]
    event=LedgerEvent(1,'TRADE',p.client_id,1,'T1','DEBT',D('1'),D('-100'),'forged-profile-hash')
    with pytest.raises(InvariantViolation,match='profile hash'): replay_ledger(p,[event])

@pytest.mark.parametrize('qty',[D('0'),D('-0.1'),D('NaN'),D('Infinity')])
def test_compliance_rejects_invalid_quantity_values(qty):
    p=SimulationEngine.sample_clients(2)[1]; state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    proposal=TradeProposal('bad-'+str(qty),p.client_id,'DEBT',Side.BUY,qty,'bad',p.profile_hash)
    prices={a:D('100') for a in ASSETS}; suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed

def test_client_profile_copies_mutable_restriction_set_to_frozenset():
    restricted={'GOLD'}
    p=ClientProfile('IMM1','Immutable','MODERATE',5,D('1000'),D('60'),restricted_assets=restricted)
    restricted.clear()
    assert p.restricted_assets==frozenset({'GOLD'})

def test_client_profile_rejects_forged_profile_hash():
    with pytest.raises(ValueError,match='profile hash'):
        ClientProfile('IMM2','Immutable','MODERATE',5,D('1000'),D('60'),profile_hash='forged')

def test_compliance_rejects_invalid_order_side():
    p=SimulationEngine.sample_clients(2)[1]; state=PortfolioState(p,p.initial_capital,peak_nav=p.initial_capital)
    proposal=TradeProposal('bad-side',p.client_id,'DEBT','HOLD',D('1'),'invalid side',p.profile_hash)
    prices={a:D('100') for a in ASSETS}; suit=SuitabilityAgent().evaluate(p,proposal,state.snapshot(),prices,state.cash)
    ev=ComplianceAgent().evaluate(p,proposal,state.snapshot(),prices,1,set(),suit)
    assert not ev.passed and 'invalid_side' in ev.reasons
