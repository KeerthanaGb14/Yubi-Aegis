from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *


class AggregationReportingAgent:
    agent_id="aggregation-reporting"
    def metrics(self, navs, peak):
        returns=[navs[i]/navs[i-1]-1 for i in range(1,len(navs)) if navs[i-1]>0]
        avg=sum(returns,D(0))/len(returns) if returns else D(0)
        variance=sum(((r-avg)**2 for r in returns),D(0))/len(returns) if returns else D(0)
        vol=variance.sqrt()*D(252).sqrt() if variance>0 else D(0)
        sharpe=(avg*D(252).sqrt()/variance.sqrt()) if variance>0 else None
        mdd=max(((p-n)/p for p,n in zip(peak,navs) if p>0),default=D(0))
        return {"total_return_pct":float((navs[-1]/navs[0]-1)*100) if navs else 0.0,"annualized_volatility_pct":float(vol*100),"sharpe_ratio":float(sharpe) if sharpe is not None else None,"max_drawdown_pct":float(mdd*100)}
