from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *


class AuditMonitoringAgent:
    agent_id="audit-monitor"
    def message(self, agent, profile, day, inputs, decision, rationale):
        return AgentMessage(digest((agent,profile.client_id,day,inputs,decision))[:20],agent,profile.client_id,day,digest(inputs),decision,rationale)
