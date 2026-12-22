import copy
import sys
from pathlib import Path

from rolemesh.changes import adopt, check_step, leave
from rolemesh.manager import Request
from rolemesh.planner import design
from rolemesh.spec import OrgSpec

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scenarios"))
import water_network as wn


def fresh():
    manager, _ = wn.build()
    return manager, manager.spec, manager.state


# --- specification ------------------------------------------------------------
def test_minimum_depends_on_the_situation():
    _, spec, state = fresh()
    assert spec.min_for("pump_operator", set()) == 2
    assert spec.min_for("pump_operator", {"peak_demand"}) == 3
    state.facts.add("leak_detected")
    assert [str(p) for p in spec.problems(state)] == ["under: leak_inspector (0/1)"]


# --- single steps ---------------------------------------------------------------
def test_step_rules_capability_compatibility_and_max():
    manager, spec, state = fresh()
    assert "lacks" in check_step(spec, state, adopt("crew_1", "pump_operator"), 1)
    assert "full" in check_step(spec, state, adopt("crew_1", "quality_guard"), 1)
    manager.commit((adopt("crew_1", "leak_inspector"),), now=1)
    assert "not compatible" in check_step(spec, state, adopt("crew_1", "quality_guard"), 1)
    assert check_step(spec, state, adopt("pump_east", "pump_operator"), 1) is None


def test_cooldown_except_when_the_agent_can_no_longer_play_the_role():
    manager, spec, state = fresh()
    manager.commit((adopt("pump_east", "pump_operator"),), now=1)
    assert "cooldown" in check_step(spec, state, leave("pump_east", "pump_operator"), 2)
    state.capabilities["pump_east"].discard("pump")
    assert check_step(spec, state, leave("pump_east", "pump_operator"), 2) is None


# --- transactions and requests ------------------------------------------------------
def test_a_role_can_be_handed_over_in_one_transaction_but_not_left_empty():
    manager, _, _ = fresh()
    assert "would create" in manager.check_transaction((leave("pump_north", "pump_operator"),), 5)
    assert manager.check_transaction(
        (leave("pump_north", "pump_operator"), adopt("crew_2", "pump_operator")), 5) is None


def test_requests_agents_change_only_their_own_roles_and_only_when_needed():
    manager, _, _ = fresh()
    (_, why1), (_, why2) = manager.handle([
        Request("crew_2", leave("pump_north", "pump_operator"), "take its place"),
        Request("crew_2", adopt("crew_2", "pump_operator"), "wants to help"),
    ], now=1)
    assert "own roles" in why1
    assert "not needed" in why2


def test_leave_request_is_accepted_with_a_handover():
    manager, _, state = fresh()
    [(_, why)] = manager.handle([Request("tank_a", leave("tank_a", "tank_manager"), "shift")], 5)
    assert why is None
    assert state.holders("tank_manager") == ["pump_east"]


# --- design and selection -------------------------------------------------------
def test_design_returns_the_shortest_plans():
    _, spec, state = fresh()
    state.capabilities["pump_south"].discard("pump")
    plans = design(spec, state, now=4)
    assert plans and all(len(p) == 2 for p in plans)
    assert all(leave("pump_south", "pump_operator") in p for p in plans)


def test_exogenous_change_of_rules_is_repaired():
    manager, spec, state = fresh()
    raw = copy.deepcopy(spec.raw)
    raw["compatibility"] = [["pump_operator", "tank_manager"]]   # tank_a may no longer hold both
    manager.update_spec(OrgSpec(raw), now=2, why="regulator: separate quality from operations")
    assert manager.spec.problems(state) == []
    assert len(state.assignment["tank_a"]) == 1


# --- whole scenario ---------------------------------------------------------------
def test_scenario_ends_well_formed():
    m = wn.run()
    kinds = [(e.kind, e.subject) for e in m.log]
    assert ("reorganise", "water_network") in kinds        # silent failure found by the manager
    assert ("handover", "tank_a") in kinds
    assert ("refused", "tank_a") in kinds                  # nobody else can guard quality
    assert m.spec.problems(m.state) == []
    assert "pump_operator" not in m.state.assignment["pump_south"]
