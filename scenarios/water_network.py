"""Water network scenario: an evening with a demand peak, a leak and a broken pump.

Cast (capabilities):
  ctrl        scada                supervisor
  pump_north  pump                 pump operator
  pump_south  pump                 pump operator; its pump breaks at t=4
  tank_a      valves, sensors      tank manager and quality guard; tries to leave at t=5
  pump_east   pump, valves         no role, on call
  crew_1      field_crew, sensors  no role, on call
  crew_2      field_crew, pump     no role

Timeline:
  t=1  peak demand: 3 pump operators needed   -> pump_east asks first, accepted;
                                                 crew_2 refused, no longer needed
  t=3  leak detected: 1 leak inspector needed -> crew_1 accepted, crew_2 refused
  t=4  pump_south's pump breaks, agent silent -> the manager notices it on its own and
                                                 applies a plan: pump_south leaves and
                                                 crew_2 adopts, in one transaction
  t=5  tank_a's shift ends, it asks to leave  -> tank_manager: handed over to pump_east;
                                                 quality_guard: refused, nobody can take over
  t=7  peak is over                           -> on-call pump_east leaves pump_operator
  t=8  leak is fixed                          -> on-call crew_1 leaves leak_inspector

Run:  python scenarios/water_network.py
"""
from pathlib import Path

from rolemesh.agents import Agent
from rolemesh.manager import OrgManager
from rolemesh.planner import cheapest
from rolemesh.spec import OrgSpec
from rolemesh.state import OrgState

SPEC = Path(__file__).resolve().parent.parent / "specs" / "water_network.yaml"



def make_agents() -> list[Agent]:
    return [
        Agent("ctrl", {"scada"}),
        Agent("pump_north", {"pump"}),
        Agent("pump_south", {"pump"}),
        Agent("tank_a", {"valves", "sensors"}, off_at=5),
        Agent("pump_east", {"pump", "valves"}, on_call=True),
        Agent("crew_1", {"field_crew", "sensors"}, on_call=True),
        Agent("crew_2", {"field_crew", "pump"}),
    ]


INITIAL = {"ctrl": ["supervisor"], "pump_north": ["pump_operator"],
           "pump_south": ["pump_operator"], "tank_a": ["tank_manager", "quality_guard"]}


def world_events(state: OrgState, agents: list[Agent], t: int) -> list[str]:
    """What happens in the network at step t; returns a description."""
    if t == 1:
        state.facts.add("peak_demand")
        return ["evening demand peak"]
    if t == 3:
        state.facts.add("leak_detected")
        return ["leak detected in zone 3"]
    if t == 4:
        state.capabilities["pump_south"].discard("pump")
        next(a for a in agents if a.name == "pump_south").down = True
        return ["pump_south's pump breaks down; the agent goes silent"]
    if t == 7:
        state.facts.discard("peak_demand")
        return ["demand back to normal"]
    if t == 8:
        state.facts.discard("leak_detected")
        return ["leak repaired"]
    return []


def build(selector=None) -> tuple[OrgManager, list[Agent]]:
    spec = OrgSpec.from_yaml(SPEC)
    state = OrgState()
    agents = make_agents()
    for a in agents:
        state.register(a.name, set(a.capabilities))
    for agent, roles in INITIAL.items():
        for role in roles:
            state.assignment[agent].add(role)
            state.since[(agent, role)] = 0
    by_name = {a.name: a for a in agents}
    manager = OrgManager(spec, state, selector=selector or cheapest,
                         consent=lambda agent, role: by_name[agent].consents(role))
    assert not spec.problems(state), spec.problems(state)
    return manager, agents


def run(steps: int = 10, selector=None) -> OrgManager:
    manager, agents = build(selector)
    for t in range(1, steps):
        for what in world_events(manager.state, agents, t):
            manager.record(t, "world", "network", what)
        requests = [r for a in agents for r in a.requests(manager.spec, manager.state, t)]
        manager.handle(requests, t)
        manager.reorganise(t)
    return manager


if __name__ == "__main__":
    m = run()
    for event in m.log:
        print(event)
    print("\nroles at the end:", {a: r for a, r in m.state.snapshot().items() if r})
    print("problems left:", m.spec.problems(m.state) or "none")
