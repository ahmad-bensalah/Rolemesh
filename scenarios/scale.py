"""How long design takes as the number of agents grows.

Builds a water network with N extra agents, each able to play two random
roles, then breaks three things at once: a demand peak, a leak, and the
tank manager losing its valves. Repairing all three needs 4 changes in
one transaction.

Run:  python scenarios/scale.py 20 40 80 160
"""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

from rolemesh.planner import design
from rolemesh.spec import OrgSpec
from rolemesh.state import OrgState

SPEC = Path(__file__).resolve().parent.parent / "specs" / "water_network.yaml"
CAPABILITIES = ["pump", "valves", "sensors", "field_crew"]


def three_problems(n: int, seed: int = 1) -> tuple[OrgSpec, OrgState]:
    spec, rnd, state = OrgSpec.from_yaml(SPEC), random.Random(seed), OrgState()
    state.register("ctrl", {"scada"})
    state.assignment["ctrl"].add("supervisor")
    for i in range(n):
        state.register(f"agent_{i:03d}", set(rnd.sample(CAPABILITIES, 2)))
    for role, need in [("pump_operator", "pump"), ("pump_operator", "pump"),
                       ("tank_manager", "valves"), ("quality_guard", "sensors")]:
        agent = next(a for a in sorted(state.assignment)
                     if need in state.capabilities[a] and not state.assignment[a])
        state.assignment[agent].add(role)
    state.facts |= {"peak_demand", "leak_detected"}
    tank = state.holders("tank_manager")[0]
    state.capabilities[tank].discard("valves")
    return spec, state


def measure(n: int) -> tuple[int, int, float]:
    spec, state = three_problems(n)
    start = time.perf_counter()
    plans = design(spec, state, now=5)
    return len(plans), min((len(p) for p in plans), default=0), time.perf_counter() - start


if __name__ == "__main__":
    sizes = [int(a) for a in sys.argv[1:]] or [20, 40, 80, 160]
    print(f"{'agents':>6}  {'plans':>5}  {'changes':>7}  {'seconds':>7}")
    for n in sizes:
        plans, changes, seconds = measure(n)
        print(f"{n:>6}  {plans:>5}  {changes:>7}  {seconds:>7.3f}")
