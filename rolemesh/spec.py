"""The organisational specification: what a well-formed organisation is.

Roles have a cardinality and the capabilities they need. Some minimums
depend on the situation: when a leak is detected, the network needs a
leak inspector; at peak demand it needs a third pump operator. Which
roles one agent may hold together is listed explicitly.

``problems(state)`` compares the current organisation with this
specification. Every reorganisation starts from that list.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

if TYPE_CHECKING:
    from .state import OrgState


@dataclass(frozen=True)
class RoleSpec:
    name: str
    min: int
    max: int
    needs: frozenset[str]


@dataclass(frozen=True)
class Condition:
    when: str      # a fact, e.g. "leak_detected"
    role: str
    min: int


@dataclass(frozen=True)
class Problem:
    kind: str                  # "under" | "over" | "incapable" | "incompatible"
    role: str
    agent: str | None = None
    detail: str = field(default="", compare=False)

    def __str__(self) -> str:
        who = f"{self.agent} as " if self.agent else ""
        return f"{self.kind}: {who}{self.role} {self.detail}".rstrip()


class OrgSpec:
    def __init__(self, raw: dict):
        self.group: str = raw["group"]
        self.roles: dict[str, RoleSpec] = {
            name: RoleSpec(name, r.get("min", 0), r.get("max", 99), frozenset(r.get("needs", [])))
            for name, r in raw["roles"].items()}
        self.conditions = [Condition(c["when"], c["role"], c["min"])
                           for c in raw.get("conditional", [])]
        self.compatible = {frozenset(p) for p in raw.get("compatibility", [])}
        rules = raw.get("rules", {})
        self.cooldown: int = rules.get("cooldown", 0)
        self.max_changes: int = rules.get("max_changes_per_transaction", 4)
        self.adopt_only_if_needed: bool = rules.get("adopt_only_if_needed", True)
        self.request_order: str = rules.get("request_order", "fifo")
        self.candidates_per_role: int = rules.get("candidates_per_role", 3)
        if self.request_order not in ("fifo", "specialised_first"):
            raise ValueError(f"unknown request_order {self.request_order!r}")
        self.raw = raw

    @classmethod
    def from_yaml(cls, path: str | Path) -> OrgSpec:
        return cls(yaml.safe_load(Path(path).read_text()))

    def min_for(self, role: str, facts: set[str]) -> int:
        active = [c.min for c in self.conditions if c.role == role and c.when in facts]
        return max([self.roles[role].min, *active])

    def playable(self, capabilities: set[str]) -> list[str]:
        """The roles an agent with these capabilities could play."""
        return [name for name, r in self.roles.items() if r.needs <= capabilities]

    def compatible_with(self, role: str, others: set[str]) -> bool:
        return all(frozenset((role, o)) in self.compatible for o in others - {role})

    def problems(self, state: OrgState) -> list[Problem]:
        found: list[Problem] = []
        for name, r in self.roles.items():
            n, lo = len(state.holders(name)), self.min_for(name, state.facts)
            if n < lo:
                found.append(Problem("under", name, detail=f"({n}/{lo})"))
            if n > r.max:
                found.append(Problem("over", name, detail=f"({n}/{r.max})"))
        for agent, roles in sorted(state.assignment.items()):
            for role in sorted(roles):
                missing = self.roles[role].needs - state.capabilities[agent]
                if missing:
                    found.append(Problem("incapable", role, agent, f"(lacks {sorted(missing)})"))
                if not self.compatible_with(role, roles):
                    found.append(Problem("incompatible", role, agent,
                                         f"(with {sorted(roles - {role})})"))
        return found
