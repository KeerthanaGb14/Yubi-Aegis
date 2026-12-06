"""Property-based checks for mandate, allocation, proposal and rounding invariants."""
from decimal import Decimal as D

import pytest

hypothesis = pytest.importorskip("hypothesis")
from hypothesis import given, settings, strategies as st

from yubi_aegis.domain import ASSETS, ClientProfile, PortfolioState, Side, TradeProposal
from yubi_aegis.agents.core import (
    ComplianceAgent,
    PortfolioStrategyAgent,
    SuitabilityAgent,
)
from yubi_aegis.domain import qty_down, qty_up

RISK_CAPS = {"CONSERVATIVE": 30, "MODERATE": 60, "AGGRESSIVE": 85}
asset_sets = st.sets(st.sampled_from(ASSETS), max_size=len(ASSETS)).map(frozenset)


@st.composite
def mandates(draw):
    risk = draw(st.sampled_from(tuple(RISK_CAPS)))
    cap = draw(st.integers(min_value=0, max_value=RISK_CAPS[risk]))
    capital = draw(st.integers(min_value=1, max_value=10_000_000))
    cash_floor = draw(st.integers(min_value=0, max_value=99))
    restricted = draw(asset_sets)
    return ClientProfile(
        client_id=f"P-{risk}-{capital}-{cap}-{cash_floor}",
        name="Generated mandate",
        risk_profile=risk,
        horizon_years=draw(st.integers(min_value=1, max_value=40)),
        initial_capital=D(capital),
        equity_cap_pct=D(cap),
        min_cash_pct=D(cash_floor),
        restricted_assets=restricted,
    )


@given(mandates())
@settings(max_examples=150, deadline=None)
def test_generated_mandates_produce_feasible_long_only_allocations(profile):
    state = PortfolioState(profile, profile.initial_capital, peak_nav=profile.initial_capital)
    prices = {asset: D("100.0000") for asset in ASSETS}
    vol = {"EQUITY": D("0.0001"), "DEBT": D("0.03"), "GOLD": D("0.12")}
    decision = PortfolioStrategyAgent().decide(profile, state.snapshot(), prices, vol, 1)
    weights = decision.weights

    assert set(weights) == set(ASSETS)
    assert all(D("0") <= weights[a] <= D("100") for a in ASSETS)
    assert sum(weights.values(), D("0")) <= D("100")
    assert weights["EQUITY"] <= profile.equity_cap_pct
    assert all(weights[a] == 0 for a in profile.restricted_assets)


@given(
    value=st.decimals(min_value="0", max_value="1000000", allow_nan=False, allow_infinity=False, places=8)
)
def test_buy_quantity_rounding_never_exceeds_requested(value):
    rounded = qty_down(value)
    assert D("0") <= rounded <= value
    assert rounded == rounded.quantize(D("0.000001"))


@given(
    value=st.decimals(min_value="0", max_value="1000000", allow_nan=False, allow_infinity=False, places=8)
)
def test_sell_quantity_rounding_is_conservative(value):
    rounded = qty_up(value)
    assert rounded >= value
    assert rounded == rounded.quantize(D("0.000001"))


@given(
    profile=mandates(),
    asset=st.sampled_from(ASSETS),
    side=st.sampled_from((Side.BUY, Side.SELL)),
    quantity=st.decimals(min_value="0.000001", max_value="100000", allow_nan=False, allow_infinity=False, places=6),
    price=st.decimals(min_value="0.0001", max_value="10000", allow_nan=False, allow_infinity=False, places=4),
)
@settings(max_examples=250, deadline=None)
def test_random_trade_proposals_never_bypass_mandate_and_balance_gates(profile, asset, side, quantity, price):
    state = PortfolioState(profile, profile.initial_capital, peak_nav=profile.initial_capital)
    prices = {name: D("100.0000") for name in ASSETS}
    prices[asset] = price
    proposal = TradeProposal(
        trade_id=f"T-{profile.client_id}-{asset}-{side.value}-{quantity}",
        client_id=profile.client_id,
        asset=asset,
        side=side,
        quantity=quantity,
        rationale="Hypothesis-generated proposal",
        profile_hash=profile.profile_hash,
    )
    suitability = SuitabilityAgent().evaluate(profile, proposal, state.snapshot(), prices, state.cash)
    result = ComplianceAgent().evaluate(profile, proposal, state.snapshot(), prices, 1, set(), suitability)

    if result.passed:
        assert asset not in profile.restricted_assets
        assert quantity > 0
        assert side == Side.BUY  # generated portfolios begin with zero holdings
        gross = (quantity * price).quantize(D("0.01"))
        fee = (gross * D("0.001")).quantize(D("0.01"))
        slippage = fee
        assert gross + fee + slippage <= profile.initial_capital
        nav_after = profile.initial_capital - fee - slippage
        equity_after = gross if asset == "EQUITY" else D("0")
        assert nav_after > 0
        assert equity_after <= profile.equity_cap_pct / D("100") * nav_after


@given(
    restricted=asset_sets,
    asset=st.sampled_from(ASSETS),
    quantity=st.decimals(min_value="0.000001", max_value="100", allow_nan=False, allow_infinity=False, places=6),
)
@settings(max_examples=100, deadline=None)
def test_any_generated_restricted_asset_is_rejected(restricted, asset, quantity):
    if asset not in restricted:
        return
    profile = ClientProfile("RESTRICTED", "Restricted client", "AGGRESSIVE", 10, D("100000"), D("85"), restricted_assets=restricted)
    state = PortfolioState(profile, profile.initial_capital, peak_nav=profile.initial_capital)
    proposal = TradeProposal("restricted-proposal", profile.client_id, asset, Side.BUY, quantity, "restricted", profile.profile_hash)
    prices = {name: D("100") for name in ASSETS}
    suitability = SuitabilityAgent().evaluate(profile, proposal, state.snapshot(), prices, state.cash)
    result = ComplianceAgent().evaluate(profile, proposal, state.snapshot(), prices, 1, set(), suitability)
    assert not result.passed
    assert "restricted_asset" in result.reasons
