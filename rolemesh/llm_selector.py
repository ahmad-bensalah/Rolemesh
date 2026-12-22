"""An LLM as the selection step of a reorganisation.

The LLM does not invent role changes. The planner has already found the
valid plans; the model only chooses one and says why. If its answer
cannot be read, or points to no plan, the cheapest plan is used. The
manager checks the chosen plan again before applying it.

The model is a plain function ``complete(prompt) -> str``, so any
provider or a local model can be used.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field

from .planner import Plan, cheapest, cost
from .spec import Problem
from .state import OrgState

PROMPT = """The organisation "{group}" no longer fits its rules:
{problems}

Current roles:
{roles}

These plans would each repair it (all were checked):
{plans}

Pick the plan that disturbs the organisation least and keeps it robust.
Answer with JSON only: {{"choice": <plan index>, "why": "<one sentence>"}}"""


@dataclass
class LLMSelector:
    complete: Callable[[str], str]
    group: str = "organisation"
    reasons: list[str] = field(default_factory=list)

    def __call__(self, problems: list[Problem], plans: list[Plan], state: OrgState) -> Plan:
        ranked = sorted(plans, key=lambda p: cost(p, state))
        prompt = PROMPT.format(
            group=self.group,
            problems="\n".join(f"- {p}" for p in problems),
            roles="\n".join(f"- {a}: {r or '-'}" for a, r in state.snapshot().items()),
            plans="\n".join(f"{i}: " + ", ".join(map(str, p)) for i, p in enumerate(ranked)))
        try:
            answer = json.loads(self.complete(prompt))
            plan = ranked[int(answer["choice"])]
            self.reasons.append(str(answer.get("why", "")))
            return plan
        except (ValueError, TypeError, KeyError, IndexError):
            self.reasons.append("unreadable answer: cheapest plan used")
            return cheapest(problems, plans, state)
