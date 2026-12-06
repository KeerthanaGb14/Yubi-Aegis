from __future__ import annotations
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_DOWN, ROUND_UP, ROUND_HALF_UP
from enum import StrEnum
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Mapping

D = Decimal
CENT = D("0.01")
QTY = D("0.000001")
PRICE_QUANT = D("0.0001")
ZERO = D("0")
ASSETS = ("EQUITY", "DEBT", "GOLD")
RISK_CAPS = {"CONSERVATIVE": D("30"), "MODERATE": D("60"), "AGGRESSIVE": D("85")}


def money(x: D) -> D: return x.quantize(CENT, rounding=ROUND_HALF_UP)
def qty_down(x: D) -> D: return x.quantize(QTY, rounding=ROUND_DOWN)
def qty_up(x: D) -> D: return x.quantize(QTY, rounding=ROUND_UP)
def canonical(obj) -> str:
    if isinstance(obj, Decimal): return format(obj, "f")
    if isinstance(obj, (set, frozenset, tuple)): return [canonical(v) for v in obj]
    if hasattr(obj, "value"): return obj.value
    if hasattr(obj, "__dict__"): return {k: canonical(v) for k,v in obj.__dict__.items()}
    return obj

def digest(obj) -> str:
    return sha256(json.dumps(canonical(obj), sort_keys=True, default=str).encode()).hexdigest()

class Side(StrEnum): BUY="BUY"; SELL="SELL"

@dataclass(frozen=True, slots=True)
class ClientProfile:
    client_id: str
    name: str
    risk_profile: str
    horizon_years: int
    initial_capital: Decimal
    equity_cap_pct: Decimal
    min_cash_pct: Decimal = D("5")
    restricted_assets: frozenset[str] = frozenset()
    liquidity_need_days: int = 30
    profile_hash: str = ""

    def __post_init__(self):
        object.__setattr__(self, "restricted_assets", frozenset(self.restricted_assets))
        if not self.client_id.strip() or not self.name.strip(): raise ValueError("client identity is required")
        if self.risk_profile not in RISK_CAPS: raise ValueError("unknown risk profile")
        if self.initial_capital <= 0: raise ValueError("capital must be positive")
        if self.horizon_years < 1 or self.liquidity_need_days < 0: raise ValueError("invalid horizon or liquidity need")
        if not D("0") <= self.equity_cap_pct <= RISK_CAPS[self.risk_profile]:
            raise ValueError("equity cap exceeds risk-profile ceiling")
        if not D("0") <= self.min_cash_pct < D("100"): raise ValueError("invalid cash floor")
        if not self.restricted_assets.issubset(set(ASSETS)): raise ValueError("unknown restricted asset")
        expected=digest((self.client_id,self.name,self.risk_profile,self.horizon_years,self.initial_capital,self.equity_cap_pct,self.min_cash_pct,self.restricted_assets,self.liquidity_need_days))
        if self.profile_hash and self.profile_hash!=expected: raise ValueError("profile hash does not match immutable mandate")
        object.__setattr__(self, "profile_hash", expected)

@dataclass(frozen=True, slots=True)
class PortfolioSnapshot:
    client_id: str
    cash: Decimal
    holdings: Mapping[str, Decimal]
    peak_nav: Decimal
    day: int
    def __post_init__(self): object.__setattr__(self, "holdings", MappingProxyType(dict(self.holdings)))

@dataclass(frozen=True, slots=True)
class AgentMessage:
    message_id: str
    agent_id: str
    client_id: str
    day: int
    inputs_hash: str
    decision: str
    rationale: str

@dataclass(frozen=True, slots=True)
class TradeProposal:
    trade_id: str
    client_id: str
    asset: str
    side: Side
    quantity: Decimal
    rationale: str
    profile_hash: str

@dataclass(frozen=True, slots=True)
class Evaluation:
    passed: bool
    reasons: tuple[str, ...]
    proposal_hash: str
    profile_hash: str
    client_id: str
    day: int

@dataclass(frozen=True, slots=True)
class TradeRecord:
    trade_id: str
    client_id: str
    asset: str
    side: str
    quantity: Decimal
    price: Decimal
    gross: Decimal
    fee: Decimal
    slippage: Decimal
    net_cash_flow: Decimal
    day: int
    profile_hash: str
    compliance_passed: bool
    suitability_passed: bool

@dataclass(frozen=True, slots=True)
class LedgerEvent:
    sequence: int
    event_type: str
    client_id: str
    day: int
    trade_id: str | None
    asset: str | None
    quantity: Decimal
    cash_delta: Decimal
    profile_hash: str

@dataclass(frozen=True, slots=True)
class MarketSnapshot:
    prices: Mapping[str, Decimal]
    regime: str
    def __post_init__(self): object.__setattr__(self, "prices", MappingProxyType(dict(self.prices)))

@dataclass(slots=True)
class PortfolioState:
    client: ClientProfile
    cash: Decimal
    holdings: dict[str, Decimal] = field(default_factory=lambda:{a:ZERO for a in ASSETS})
    peak_nav: Decimal = ZERO
    day: int = 0
    def snapshot(self): return PortfolioSnapshot(self.client.client_id,self.cash,self.holdings,self.peak_nav,self.day)
    def nav(self, prices): return money(self.cash + sum((self.holdings[a]*prices[a] for a in ASSETS), ZERO))
