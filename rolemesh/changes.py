"""Role changes, the unit of every reorganisation.

There are two kinds: ``adopt`` and ``leave``. A swap is a leave and an
adopt in the same transaction. ``check_step`` holds the rules that every
single step must follow. The rules on the whole organisation (minimums)
are checked only at the end of a transaction, so that a role can be
handed over without a moment where it is empty.
"""
from __future__ import annotations

from dataclasses import dataclass

from .spec import OrgSpec
from .state import OrgState


@dataclass(frozen=True, order=True)
class Change:
    kind: str     # "adopt" | "leave"
    agent: str
    role: str

    def __str__(self) -> str:
        return f"{self.agent} {self.kind}s {self.role}"


def adopt(agent: str, role: str) -> Change:
    return Change("adopt", agent, role)


def leave(agent: str, role: str) -> Change:
    return Change("leave", agent, role)


def check_step(spec: OrgSpec, state: OrgState, change: Change, now: int) -> str | None:
    """Return why this step is not allowed, or None."""
    if change.role not in spec.roles:
        return f"unknown role {change.role}"
    if change.agent not in state.assignment:
        return f"unknown agent {change.agent}"
    roles = state.assignment[change.agent]
    if change.kind == "adopt":
        if change.role in roles:
            return f"{change.agent} already plays {change.role}"
        missing = spec.roles[change.role].needs - state.capabilities[change.agent]
        if missing:
            return f"{change.agent} lacks {sorted(missing)} for {change.role}"
        if not spec.compatible_with(change.role, roles):
            return f"{change.role} is not compatible with {sorted(roles)}"
        if len(state.holders(change.role)) >= spec.roles[change.role].max:
            return f"{change.role} is full ({spec.roles[change.role].max})"
        return None
    if change.kind == "leave":
        if change.role not in roles:
            return f"{change.agent} does not play {change.role}"
        since = state.since.get((change.agent, change.role), -10**9)
        incapable = spec.roles[change.role].needs - state.capabilities[change.agent]
        if now - since < spec.cooldown and not incapable:
            return f"{change.agent} took {change.role} at t={since}; cooldown is {spec.cooldown}"
        return None
    return f"unknown change {change.kind}"


def apply(state: OrgState, change: Change, now: int) -> None:
    if change.kind == "adopt":
        state.assignment[change.agent].add(change.role)
        state.since[(change.agent, change.role)] = now
    else:
        state.assignment[change.agent].discard(change.role)
        state.since.pop((change.agent, change.role), None)
