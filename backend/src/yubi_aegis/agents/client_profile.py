from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Mapping
from types import MappingProxyType
from ..domain import *


class ClientProfileAgent:
    agent_id="client-profile"
    def validate(self, profile: ClientProfile, day: int) -> AgentMessage:
        return AgentMessage(digest((profile.profile_hash,day))[:20],self.agent_id,profile.client_id,day,profile.profile_hash,"PROFILE_ACCEPTED","Immutable mandate registered")
