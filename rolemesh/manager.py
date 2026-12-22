"""The organisation manager: the only component that changes roles.

Reorganisation comes from two places:

* endogenous, bottom-up: agents ask to adopt or leave a role
  (``handle``). Requests are served first come, first served, or the
  most specialised agents first (``request_order``). Each one is
  a transaction of one change, accepted only if it creates no new
  problem in the organisation. A request to leave that would leave a
  role short is accepted only with a handover: other agents take over in
  the same transaction;
* organisation-driven: after the requests, the manager compares the
  organisation with its specification and, if something is still wrong,
  runs the four steps of a reorganisation: monitoring, design,
  selection, implementation (``reorganise``).

Plans are proposals, not orders: every agent asked to adopt a role in a
plan is asked for its consent. If one declines, that change is excluded
and the manager looks for another plan.

A designer can also change the specification while the system runs
(``update_spec``, exogenous reorganisation); the manager then repairs
the organisation to fit the new rules.

Every plan is applied as a transaction: all of its changes, or none.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .changes import Change, adopt, apply, check_step
from .planner import Plan, Selector, cheapest, design
from .spec import OrgSpec
from .state import OrgState


@dataclass(frozen=True)
class Request:
    agent: str
    change: Change
    reason: str


@dataclass(frozen=True)
class Event:
    t: int
    kind: str
    subject: str
    detail: str

    def __str__(self) -> str:
        return f"t={self.t:<2} {self.kind:<10} {self.subject:<11} {self.detail}"


class OrgManager:
    def __init__(self, spec: OrgSpec, state: OrgState, selector: Selector = cheapest,
                 consent: Callable[[str, str], bool] | None = None, consent_rounds: int = 5):
        self.spec, self.state, self.selector = spec, state, selector
        self.consent = consent or (lambda agent, role: True)
        self.consent_rounds = consent_rounds
        self.log: list[Event] = []

    # --- transactions -----------------------------------------------------
    def check_transaction(self, changes: Plan, now: int) -> str | None:
        """Why this set of changes may not be applied together, or None."""
        if len(changes) > self.spec.max_changes:
            return f"{len(changes)} changes, more than {self.spec.max_changes} at once"
        before = set(self.spec.problems(self.state))
        trial = self.state.copy()
        for c in changes:
            why = check_step(self.spec, trial, c, now)
            if why:
                return why
            apply(trial, c, now)
        new = [p for p in self.spec.problems(trial) if p not in before]
        if new:
            return "would create: " + "; ".join(map(str, new))
        return None

    def commit(self, changes: Plan, now: int) -> None:
        for c in changes:
            apply(self.state, c, now)

    # --- endogenous: agents' requests ---------------------------------------
    def order(self, requests: list[Request]) -> list[Request]:
        """The order requests are served in.

        ``fifo``: as they came. ``specialised_first``: requests to leave
        first, then requests to adopt from the agents able to play the
        fewest roles, so versatile agents stay free for other roles. Ties
        keep the order they came in.
        """
        if self.spec.request_order == "fifo":
            return list(requests)

        def key(r: Request) -> tuple:
            if r.change.kind == "leave":
                return (0, 0)
            return (1, len(self.spec.playable(self.state.capabilities.get(r.agent, set()))))
        return sorted(requests, key=key)

    def handle(self, requests: list[Request], now: int) -> list[tuple[Request, str | None]]:
        decisions = []
        for r in self.order(requests):
            why = self._refusal(r, now)
            if why is None:
                self.commit((r.change,), now)
                self.record(now, "accepted", r.agent, f"{r.change.kind} {r.change.role} ({r.reason})")
            elif r.change.kind == "leave" and why.startswith("would create"):
                plan = self._handover(r.change, now)
                if plan:
                    self.commit(plan, now)
                    self.record(now, "handover", r.agent, f"leave {r.change.role} ({r.reason}): "
                              + ", ".join(map(str, plan)))
                    why = None
                else:
                    why += "; nobody can take over"
                    self.record(now, "refused", r.agent, f"leave {r.change.role}: {why}")
            else:
                self.record(now, "refused", r.agent, f"{r.change.kind} {r.change.role}: {why}")
            decisions.append((r, why))
        return decisions

    def _handover(self, change: Change, now: int) -> Plan | None:
        """A plan where the agent leaves and others take over, in one transaction."""
        trial = self.state.copy()
        apply(trial, change, now)
        plan, _ = self._find_plan(trial, (change,), now, {adopt(change.agent, change.role)})
        return plan

    def _find_plan(self, start: OrgState, prefix: Plan, now: int,
                   excluded: set[Change]) -> tuple[Plan | None, int]:
        """Design, select and get consent. Returns the plan and how many were found."""
        problems = self.spec.problems(start)
        for _ in range(self.consent_rounds):
            plans = [(*prefix, *p) for p in design(self.spec, start, now,
                                                   exclude=frozenset(excluded))]
            plans = [p for p in plans if self.check_transaction(p, now) is None]
            if not plans:
                return None, 0
            plan = self.selector(problems, plans, self.state)
            if plan not in plans or self.check_transaction(plan, now):
                plan = cheapest(problems, plans, self.state)  # never trust the selector blindly
            declined = [c for c in plan if c.kind == "adopt" and not self.consent(c.agent, c.role)]
            if not declined:
                return plan, len(plans)
            for c in declined:
                self.record(now, "declined", c.agent, f"will not adopt {c.role}")
                excluded.add(c)
        return None, 0

    def _refusal(self, r: Request, now: int) -> str | None:
        if r.change.agent != r.agent:
            return "an agent may only ask to change its own roles"
        role = r.change.role
        if (r.change.kind == "adopt" and self.spec.adopt_only_if_needed and role in self.spec.roles
                and len(self.state.holders(role)) >= self.spec.min_for(role, self.state.facts)):
            return f"{role} is not needed now"
        return self.check_transaction((r.change,), now)

    # --- organisation-driven reorganisation --------------------------------
    def reorganise(self, now: int) -> Plan | None:
        problems = self.spec.problems(self.state)                 # monitoring
        if not problems:
            return None
        self.record(now, "monitor", self.spec.group, "; ".join(map(str, problems)))
        plan, found = self._find_plan(self.state, (), now, set())  # design, selection, consent
        if plan is None:
            self.record(now, "no plan", self.spec.group, "the organisation stays ill-formed")
            return None
        self.commit(plan, now)                                       # implementation
        self.record(now, "reorganise", self.spec.group,
                    f"{found} plan(s) found, applied: " + ", ".join(map(str, plan)))
        return plan

    # --- exogenous: the designer changes the rules ------------------------------
    def update_spec(self, spec: OrgSpec, now: int, why: str) -> None:
        self.spec = spec
        self.record(now, "new spec", spec.group, why)
        self.reorganise(now)

    def record(self, t: int, kind: str, subject: str, detail: str) -> None:
        self.log.append(Event(t, kind, subject, detail))
