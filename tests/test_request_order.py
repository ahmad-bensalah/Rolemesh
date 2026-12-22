import sys
from pathlib import Path

import pytest

from rolemesh.changes import adopt, leave
from rolemesh.manager import Request
from rolemesh.spec import OrgSpec

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scenarios"))
import water_network as wn


def peak_with_two_volunteers(order: str):
    manager, _ = wn.build()
    manager.spec.request_order = order
    manager.state.register("pump_west", {"pump"})            # can only run pumps
    manager.state.facts.add("peak_demand")                   # one more operator needed
    requests = [Request("pump_east", adopt("pump_east", "pump_operator"), "short"),
                Request("pump_west", adopt("pump_west", "pump_operator"), "short")]
    return manager, manager.handle(requests, now=1)


def test_fifo_serves_the_first_request():
    manager, _ = peak_with_two_volunteers("fifo")
    assert "pump_operator" in manager.state.assignment["pump_east"]
    assert not manager.state.assignment["pump_west"]


def test_specialised_first_keeps_the_versatile_agent_free():
    manager, decisions = peak_with_two_volunteers("specialised_first")
    assert "pump_operator" in manager.state.assignment["pump_west"]
    assert not manager.state.assignment["pump_east"]          # still free for tank_manager
    assert [r.agent for r, _ in decisions] == ["pump_west", "pump_east"]


def test_leave_requests_are_served_before_adopt_requests():
    manager, _ = wn.build()
    manager.spec.request_order = "specialised_first"
    requests = [Request("crew_1", adopt("crew_1", "leak_inspector"), "x"),
                Request("tank_a", leave("tank_a", "tank_manager"), "y")]
    assert [r.change.kind for r in manager.order(requests)] == ["leave", "adopt"]


def test_unknown_order_is_rejected():
    raw = OrgSpec.from_yaml(wn.SPEC).raw
    raw["rules"]["request_order"] = "random"
    with pytest.raises(ValueError):
        OrgSpec(raw)
