from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *
import random


class MarketIntelligenceAgent:
    agent_id="market-intelligence"
    def __init__(self, seed:int): self.seed=seed
    def path(self, days:int, stress:bool=False):
        rng=random.Random(self.seed); prices={"EQUITY":D("100"),"DEBT":D("100"),"GOLD":D("100")}; out=[]
        for day in range(1,days+1):
            shock={"EQUITY":D(str(rng.uniform(-.016,.016))),"DEBT":D(str(rng.uniform(-.002,.002))),"GOLD":D(str(rng.uniform(-.007,.007)))}
            if stress and day in (90,180,270,360,450): shock["EQUITY"]-=D("0.10"); shock["DEBT"]-=D("0.012"); shock["GOLD"]+=D("0.025")
            prices={a:max(PRICE_QUANT,(prices[a]*(D(1)+shock[a])).quantize(PRICE_QUANT)) for a in ASSETS}
            out.append(MarketSnapshot(prices,"STRESS" if stress and day%90==0 else "NORMAL"))
        return out
