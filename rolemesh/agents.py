"""Agents that ask to change their own roles.

The policy here is a small set of rules, on purpose, so the scenario and
the tests are deterministic. Each agent looks at the organisation and at
its own capabilities, and may ask:

* to leave a role it can no longer play (it lost a capability);
* to adopt a role the organisation is short of, if it has no role;
* to leave a role it took to help, once the organisation no longer
  needs it (``on_call`` agents);
* to leave its roles at the end of its shift (``off_at``).

An agent that is down asks nothing; the manager has to notice it.
When a plan offers an agent a role, the agent may decline (``refuses``).
Asking is all an agent can do. The manager decides.
"""
from __future__ import annotations

from dataclasses import dataclass

from .changes import adopt, leave
from .manager import Request
from .spec import OrgSpec
from .state import OrgState


@dataclass
class Agent:
    name: str
    capabilities: set[str]
    on_call: bool = False
    off_at: int | None = None
    down: bool = False          # a failed agent sends nothing
    refuses: frozenset[str] = frozenset()   # roles it will not take when a plan offers them

    def requests(self, spec: OrgSpec, state: OrgState, now: int) -> list[Request]:
        if self.down:
            return []
        me, out = self.name, []
        roles = state.assignment[me]
        caps = state.capabilities[me]
        for role in sorted(roles):
            if not spec.roles[role].needs <= caps:
                out.append(Request(me, leave(me, role), "lost a capability"))
        if not roles:
            for role, r in spec.roles.items():
                if r.needs <= caps and len(state.holders(role)) < spec.min_for(role, state.facts):
                    out.append(Request(me, adopt(me, role), f"{role} is short"))
                    break
        if self.on_call:
            for role in sorted(roles):
                if len(state.holders(role)) > spec.min_for(role, state.facts):
                    out.append(Request(me, leave(me, role), "no longer needed"))
        if self.off_at == now:
            out += [Request(me, leave(me, role), "end of shift") for role in sorted(roles)]
        return out

    def consents(self, role: str) -> bool:
        """Answer the manager when a plan offers this agent a role."""
        return not self.down and role not in self.refuses
