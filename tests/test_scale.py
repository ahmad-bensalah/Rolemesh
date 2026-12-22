import sys
from pathlib import Path

from rolemesh.changes import apply
from rolemesh.planner import candidate_changes, design

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scenarios"))
import scale


def test_three_problems_at_once_need_four_changes_and_are_repaired():
    spec, state = scale.three_problems(40)
    plans = design(spec, state, now=5)
    assert plans and {len(p) for p in plans} == {4}
    trial = state.copy()

    for change in plans[0]:
        apply(trial, change, 5)
    assert spec.problems(trial) == []


def test_only_a_few_candidates_are_tried_per_short_role():
    spec, state = scale.three_problems(200)
    adopts = [c for c in candidate_changes(spec, state, now=5) if c.kind == "adopt"]
    per_role = {r: sum(c.role == r for c in adopts) for r in {c.role for c in adopts}}
    assert per_role and max(per_role.values()) <= spec.candidates_per_role
    assert all(not state.assignment[c.agent] for c in adopts)   # free agents first


def test_design_stays_fast_with_many_agents():
    plans, changes, seconds = scale.measure(200)
    assert plans and changes == 4
    assert seconds < 2.0
