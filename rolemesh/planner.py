"""Design and selection: find role changes that repair the organisation.

Design is a breadth-first search over role changes. Each candidate step
is checked with ``check_step`` on a copy of the organisation. The search
stops at the first depth where some plans leave no problem at all, so
the plans it returns are the shortest ones. It goes as deep as a
transaction may be long (``max_changes_per_transaction``).

To keep the search small with many agents, only the best few agents are
tried for each short role (``candidates_per_role``): free agents first,
then the most specialised, then by name. The plans found are still
shortest among those candidates, not among all agents.

Selection then picks one plan. The default is the cheapest: fewest
changes first, then agents that already hold the fewest roles, so that
the busiest agents are disturbed least. An LLM can be plugged in as a
selector instead (see ``llm_selector.py``); it only ever chooses among
plans that were already found to be valid.
"""
from __future__ import annotations

from collections.abc import Callable

from .changes import Change, adopt, apply, check_step, leave
from .spec import OrgSpec, Problem
from .state import OrgState

Plan = tuple[Change, ...]
Selector = Callable[[list[Problem], list[Plan], OrgState], Plan]


def candidate_changes(spec: OrgSpec, state: OrgState, now: int,
                      exclude: frozenset[Change] = frozenset()) -> list[Change]:
    found: set[Change] = set()
    for p in spec.problems(state):
        if p.kind == "under":
            able = [a for a in state.assignment
                    if adopt(a, p.role) not in exclude
                    and check_step(spec, state, adopt(a, p.role), now) is None]
            able.sort(key=lambda a: (len(state.assignment[a]),
                                     len(spec.playable(state.capabilities[a])), a))
            found.update(adopt(a, p.role) for a in able[:spec.candidates_per_role])
        elif p.kind in ("incapable", "incompatible", "over"):
            agents = [p.agent] if p.agent else state.holders(p.role)
            found.update(leave(a, p.role) for a in agents)
    return sorted(c for c in found - exclude if check_step(spec, state, c, now) is None)


def design(spec: OrgSpec, state: OrgState, now: int, max_depth: int | None = None,
           exclude: frozenset[Change] = frozenset()) -> list[Plan]:
    """Shortest plans that leave no problem, never using a change in ``exclude``."""
    max_depth = spec.max_changes if max_depth is None else max_depth
    frontier: list[tuple[Plan, OrgState]] = [((), state)]
    seen: set[frozenset[Change]] = set()
    for _ in range(max_depth):
        solutions, nxt = [], []
        for plan, st in frontier:
            for change in candidate_changes(spec, st, now, exclude):
                key = frozenset((*plan, change))
                if key in seen:
                    continue
                seen.add(key)
                st2 = st.copy()
                apply(st2, change, now)
                new_plan = (*plan, change)
                if not spec.problems(st2):
                    solutions.append(new_plan)
                else:
                    nxt.append((new_plan, st2))
        if solutions:
            return solutions
        frontier = nxt
    return []


def cost(plan: Plan, state: OrgState) -> tuple:
    busy = sum(len(state.assignment[c.agent]) for c in plan if c.kind == "adopt")
    return (len(plan), busy, [str(c) for c in plan])


def cheapest(problems: list[Problem], plans: list[Plan], state: OrgState) -> Plan:
    return min(plans, key=lambda p: cost(p, state))
