"""Compatibility facade; agent implementations live in focused modules."""
from .client_profile import ClientProfileAgent
from .market_intel import MarketIntelligenceAgent
from .strategy import TargetDecision, PortfolioStrategyAgent
from .risk import RiskManagementAgent
from .suitability import SuitabilityAgent
from .compliance import ComplianceAgent
from .execution import ExecutionAgent
from .rebalancing import RebalancingAgent
from .audit import AuditMonitoringAgent
from .reporting import AggregationReportingAgent
