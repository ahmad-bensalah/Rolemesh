import json
import sys
from pathlib import Path

from rolemesh.changes import adopt, leave
from rolemesh.llm_selector import LLMSelector
from rolemesh.manager import OrgManager

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scenarios"))
import water_network as wn


def test_llm_chooses_among_checked_plans_only():
    prompts = []

    def fake_llm(prompt: str) -> str:
        prompts.append(prompt)
        return json.dumps({"choice": 0, "why": "fewest changes"})

    selector = LLMSelector(fake_llm, group="water_network")
    m = wn.run(selector=selector)
    assert len(prompts) == 2                     # the t=4 repair and the t=5 handover
    assert "pump_south leaves pump_operator" in prompts[0]
    assert "pump_east adopts tank_manager" in prompts[1]
    assert selector.reasons and m.spec.problems(m.state) == []


def test_unreadable_answer_falls_back_to_the_cheapest_plan():
    selector = LLMSelector(lambda p: "let crew_1 run the pumps", group="water_network")
    m = wn.run(selector=selector)
    assert "unreadable answer: cheapest plan used" in selector.reasons
    assert m.spec.problems(m.state) == []


def test_a_plan_the_planner_did_not_find_is_never_applied():
    manager, _ = wn.build()
    manager.selector = lambda problems, plans, state: (adopt("crew_1", "supervisor"),)
    manager.state.capabilities["pump_south"].discard("pump")
    plan = manager.reorganise(now=4)
    assert leave("pump_south", "pump_operator") in plan
    assert "supervisor" not in manager.state.assignment["crew_1"]
    assert isinstance(manager, OrgManager)
