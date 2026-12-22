"""The organisational entity: who plays which role, right now.

It also holds what the organisation knows about its agents (their
capabilities, which can be lost, e.g. when a pump breaks) and about the
world (facts such as ``peak_demand``).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field


@dataclass
class OrgState:
    capabilities: dict[str, set[str]] = field(default_factory=dict)
    assignment: dict[str, set[str]] = field(default_factory=dict)
    since: dict[tuple[str, str], int] = field(default_factory=dict)  # (agent, role) -> tick
    facts: set[str] = field(default_factory=set)

    def register(self, agent: str, capabilities: set[str]) -> None:
        self.capabilities[agent] = set(capabilities)
        self.assignment.setdefault(agent, set())

    def holders(self, role: str) -> list[str]:
        return sorted(a for a, roles in self.assignment.items() if role in roles)

    def copy(self) -> OrgState:
        return copy.deepcopy(self)

    def snapshot(self) -> dict[str, list[str]]:
        return {a: sorted(r) for a, r in self.assignment.items()}
