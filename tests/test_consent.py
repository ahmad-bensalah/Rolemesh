import sys
from pathlib import Path

from rolemesh.changes import adopt, leave
from rolemesh.manager import Request

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scenarios"))
import water_network as wn


def broken_pump_without_peak():
    manager, agents = wn.build()
    manager.state.capabilities["pump_south"].discard("pump")
    return manager, {a.name: a for a in agents}


def test_by_default_the_cheapest_plan_is_applied():
    manager, _ = broken_pump_without_peak()
    plan = manager.reorganise(now=4)
    assert adopt("crew_2", "pump_operator") in plan


def test_a_declined_role_leads_to_another_plan():
    manager, agents = broken_pump_without_peak()
    agents["crew_2"].refuses = frozenset({"pump_operator"})
    plan = manager.reorganise(now=4)
    assert adopt("pump_east", "pump_operator") in plan
    assert leave("pump_south", "pump_operator") in plan
    assert ("declined", "crew_2") in [(e.kind, e.subject) for e in manager.log]
    assert manager.spec.problems(manager.state) == []


def test_when_everyone_declines_there_is_no_plan():
    manager, agents = broken_pump_without_peak()
    for name in ("crew_2", "pump_east"):
        agents[name].refuses = frozenset({"pump_operator"})
    assert manager.reorganise(now=4) is None
    assert manager.log[-1].kind == "no plan"


def test_a_handover_needs_the_successor_to_agree():
    manager, agents = wn.build()
    agents = {a.name: a for a in agents}
    agents["pump_east"].refuses = frozenset({"tank_manager"})
    [(_, why)] = manager.handle([Request("tank_a", leave("tank_a", "tank_manager"), "shift")], 5)
    assert why and "nobody can take over" in why
    assert manager.state.holders("tank_manager") == ["tank_a"]
