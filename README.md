<p align="center">
  <img src="assets/rolemesh-logo.svg" alt="Rolemesh logo: four agents in a mesh, each coloured by its role; one agent is empty and dashed, and a curved arrow carries a role from it to another agent" width="168">
</p>

<h1 align="center">Rolemesh</h1>

<p align="center">
  Dynamic reorganisation for multi-agent systems:<br>
  agents ask to change roles, and the organisation hands roles over or repairs itself.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/organisation-MOISE%2B%20style-1E3A8A" alt="MOISE+ style organisation">
  <img src="https://img.shields.io/badge/reorganisation-monitor%20%C2%B7%20design%20%C2%B7%20select%20%C2%B7%20apply-0F766E" alt="Reorganisation in four steps">
  <a href="https://github.com/ahmad-bensalah/Rolemesh/actions/workflows/ci.yml"><img src="https://github.com/ahmad-bensalah/Rolemesh/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/tests-23-2F855A?logo=pytest&logoColor=white" alt="23 tests">
</p>

<p align="center">
  <a href="#an-evening-on-the-water-network">Scenario</a>
  ·
  <a href="#architecture">Architecture</a>
  ·
  <a href="#the-rules">Rules</a>
  ·
  <a href="#an-llm-in-the-selection-step">LLM selection</a>
  ·
  <a href="#local-setup">Local setup</a>
  ·
  <a href="#limits">Limits</a>
</p>

<br>

In most agent systems, roles are set when the system starts and never
change. Real systems change all the time: a pump breaks, demand peaks,
a leak needs a field crew, a shift ends. Rolemesh keeps the organisation
explicit, as roles with a cardinality, the capabilities they need, and
minimums that depend on the situation. It lets the organisation change
while the system runs, without ever going through a state that breaks
its own rules.

Changes come from three places. Agents ask to adopt or leave a role.
The manager notices problems no one reported. A designer changes the
rules. Every change is a transaction: a role is handed over in one step,
so it is never left empty in between.

## An evening on the water network

<p align="center">
  <img src="assets/scenario.svg" alt="Five cards on a timeline. t=1, demand peak: 3 pump operators are needed; pump_east asked first and is accepted, crew_2 is refused because the role is no longer short. t=3, leak in zone 3: crew_1 is accepted as leak inspector, crew_2 refused, one inspector is the maximum. t=4, a pump breaks and pump_south goes silent: the manager finds it during monitoring and applies one plan, pump_south leaves and crew_2 adopts, in one transaction. t=5, end of shift: tank_a asks to leave both roles; tank_manager is handed over to pump_east, quality_guard is refused because nobody else can guard water quality. t=7 and 8, back to normal: the on-call helpers pump_east and crew_1 leave; the organisation is well-formed with 0 problems left." width="900">
</p>

The cards are the real output of `python scenarios/water_network.py`.
Seven agents run a small water network. The rules are in
[`specs/water_network.yaml`](specs/water_network.yaml): 2 pump operators
normally, 3 at peak demand, a leak inspector only while there is a leak,
and one quality guard at all times.

```
t=1  accepted   pump_east   adopt pump_operator (pump_operator is short)
t=1  refused    crew_2      adopt pump_operator: pump_operator is not needed now
t=3  accepted   crew_1      adopt leak_inspector (leak_inspector is short)
t=4  world      network     pump_south's pump breaks down; the agent goes silent
t=4  monitor    water_network incapable: pump_south as pump_operator (lacks ['pump'])
t=4  reorganise water_network 1 plan(s) found, applied: pump_south leaves pump_operator, crew_2 adopts pump_operator
t=5  refused    tank_a      leave quality_guard: would create: under: quality_guard (0/1); nobody can take over
t=5  handover   tank_a      leave tank_manager (end of shift): tank_a leaves tank_manager, pump_east adopts tank_manager
t=7  accepted   pump_east   leave pump_operator (no longer needed)
t=8  accepted   crew_1      leave leak_inspector (no longer needed)
```

The broken pump is the case that matters. `pump_south` goes silent, so
no agent reports anything. The manager finds the problem by comparing
the organisation with its rules. It then searches for the shortest
repair and applies it as one transaction. At t=5, the same search turns
`tank_a`'s request to leave into a handover for one role. For the other
role it finds no one who could take over, so it refuses.

## At a glance

<p align="center">
  <img src="assets/architecture.gif" alt="Animated diagram, How Rolemesh Reorganises a Team of Agents: Agents ask to change roles. The manager hands roles over, or repairs the organisation." width="900">
</p>

This animation follows one step of the organisation manager. Agents ask to leave or adopt roles: leaves come first and need a handover if a role would go short, then adoptions, least versatile agents first, one rule-checked change at a time. If a role is still uncovered, the manager monitors, searches for the shortest repair plans, picks the cheapest one and applies it as a single transaction. The result is an organisation where every role is covered. The detailed design is in the next section.

## Architecture

<p align="center">
  <img src="docs/architecture.svg" alt="Agents, the world and the designer feed the organisation manager. Requests are handled first, the most specialised agents first, one change per transaction, accepted if they create no new problem, with a handover for a leave that would empty a role. If something is still wrong, the manager runs 1 monitoring, 2 design by breadth-first search, 3 selection of the cheapest plan or by an LLM among checked plans, and 4 implementation as one transaction. Accepted changes update the organisational state, which holds roles, capabilities and facts; the spec is in YAML." width="900">
</p>

At each step, the manager:

1. **handles requests**. Requests to leave come first. Then requests to
   adopt, from the agents able to play the fewest roles first, so
   versatile agents stay free; ties keep the order they came in. A
   request is one change. It is refused if an agent asks for someone else's role, if it
   asks to adopt a role that is not short, if a step breaks a rule, or if
   the change would create a problem the organisation did not have. A
   request to leave that would leave a role short is accepted only if
   the manager finds a **handover**, in which other agents take the role
   in the same transaction;
2. **reorganises** if something is still wrong, in the four steps of a
   reorganisation:
   - *monitoring*: `spec.problems(state)` lists roles under their
     minimum, agents that can no longer play their role, and roles held
     together that should not be;
   - *design*: a breadth-first search over adopt and leave steps, each
     one checked, which returns the shortest plans that leave no
     problem. It searches as deep as a transaction may be long, and it
     tries only the best few agents for each short role;
   - *selection*: the cheapest plan, with the fewest changes first, then
     the least busy agents. An LLM can do this step instead;
   - *consent*: every agent the plan asks to adopt a role may decline.
     That change is then excluded and the manager looks for another plan;
   - *implementation*: the plan is applied as one transaction, all of it
     or nothing.

A designer can replace the rules while the system runs (`update_spec`).
The manager then repairs the organisation to fit the new rules. The
tests do this: a regulator forbids holding the tank and quality roles
together, and `tank_a` gives one of them up to another agent.

## The rules

| Rule | Where | Checked |
|---|---|---|
| Role cardinality, min and max | `roles:` | max at each step, min at the end of a transaction |
| Minimums that depend on the situation | `conditional:` (e.g. `peak_demand` → 3 operators) | at the end of a transaction, and by monitoring |
| Capabilities a role needs | `needs:` | at each `adopt`; an agent that loses one is *incapable* |
| Roles one agent may combine | `compatibility:` | at each `adopt`, and by monitoring |
| Stability | `cooldown: 2` | a new role is kept 2 ticks, unless the agent can no longer play it |
| No useless moves | `adopt_only_if_needed` | a request to adopt a role that is not short is refused |
| Who is served first | `request_order: specialised_first` | leaves first, then the most specialised agents (`fifo` keeps arrival order) |
| Size of a change | `max_changes_per_transaction: 4` | for each transaction; also how deep design searches |
| Search width | `candidates_per_role: 3` | design tries the 3 best agents per short role: free, then specialised |

| Module | What it does |
|---|---|
| [`spec.py`](rolemesh/spec.py) | Loads the rules; `problems(state)` |
| [`state.py`](rolemesh/state.py) | Who plays which role and since when, capabilities, facts |
| [`changes.py`](rolemesh/changes.py) | `adopt` / `leave` and the rules for one step |
| [`planner.py`](rolemesh/planner.py) | Design (breadth-first search) and the default selection |
| [`manager.py`](rolemesh/manager.py) | Requests, handovers, the four-step reorganisation, transactions, spec updates |
| [`agents.py`](rolemesh/agents.py) | Agents that ask to change their own roles |
| [`llm_selector.py`](rolemesh/llm_selector.py) | An LLM as the selection step |

## Plans are proposals

```python
Agent("crew_2", {"field_crew", "pump"}, refuses=frozenset({"pump_operator"}))
```

When a plan asks an agent to adopt a role, the manager asks the agent
first. If it declines, the manager records it, excludes that change, and
designs again. In the water network, if `crew_2` declines to run the
pumps, `pump_east` is asked instead. If everyone able to play the role
declines, the organisation stays ill-formed, and the log says so. A
handover works the same way: an agent may leave a role only if its
successor agrees to take it.

## An LLM in the selection step

```python
from rolemesh.llm_selector import LLMSelector
from rolemesh.manager import OrgManager

def complete(prompt: str) -> str:
    ...  # any model; it answers {"choice": <plan index>, "why": "..."}

manager = OrgManager(spec, state, selector=LLMSelector(complete, group="water_network"))
```

The model never writes role changes. It sees the problems, the current
roles and the plans the planner already checked, and it picks one. If
the answer cannot be read, the cheapest plan is used. If a selector
returns a plan the planner did not find, the manager ignores it and
uses the cheapest plan. A test checks this with a selector that tries to
make a field crew supervisor.

## Where the ideas come from

| Source | Where it shows up |
|---|---|
| Hübner, Sichman, Boissier: MOISE+ and its reorganisation process | roles, cardinality and compatibility in the spec; the four steps monitoring, design, selection, implementation |
| Ferber: Agent-Group-Role | agents act only through the roles they hold, and roles change while the group goes on |
| Demazeau: Vowels | the Organisation is explicit and separate from the Agents; the Environment (the network) changes the organisation's needs |
| Boissier et al.: Multi-Agent Oriented Programming | the organisation as a first-class object that agents can see and ask to change |

## Scale

```bash
python scenarios/scale.py 20 40 80 160
```

This builds a network with N extra agents and breaks three things at
once: a demand peak, a leak, and a tank manager that loses its valves.
The repair needs 4 changes in one transaction. Measured on a laptop:

| Agents | Before: plans | Before: seconds | Now: plans | Now: seconds |
|---:|---:|---:|---:|---:|
| 20 | 0 | 0.07 | 41 | 0.02 |
| 40 | 0 | 0.51 | 41 | 0.04 |
| 80 | 0 | 3.95 | 41 | 0.07 |
| 160 | 0 | 33.5 | 41 | 0.15 |

Before, the search stopped at 3 changes, so it found no repair at all.
It also tried every agent for every short role, so its time grew very
fast with the number of agents. Now it searches up to the transaction
limit and tries only the 3 best candidates per short role, and its time
grows in line with the number of agents. The price of this: plans are
shortest among those candidates, not among all agents.

## Local setup

Python 3.10 or later.

```bash
git clone https://github.com/ahmad-bensalah/Rolemesh.git
cd Rolemesh
pip install -e ".[dev]"
python scenarios/water_network.py
```

## Verification

```bash
pytest -q
ruff check .
```

There are 23 tests:
- the rules for minimums, single steps and the cooldown;
- handover in one transaction, and the refusals for requests;
- shortest plans, and the repair after an exogenous change of the rules;
- the whole scenario;
- three tests of the LLM selector with fake models;
- four tests of consent: declined roles, no plan left, handover refused;
- four tests of request order: specialised agents first, leaves before adopts;
- three tests of scale: a 4-change repair, the bounded candidates, and time with 200 agents.

On every push to `main` and every pull request, CI lints, runs the tests
and runs the scenario.

## Layout

| Path | Contents |
|---|---|
| [`rolemesh/`](rolemesh/) | Spec, state, changes, planner, manager, agents, LLM selector |
| [`specs/`](specs/) | The water network's organisation |
| [`scenarios/`](scenarios/) | The water network scenario and the scale benchmark |
| [`tests/`](tests/) | Unit and scenario tests |
| [`docs/`](docs/) | Architecture diagram |
| [`assets/`](assets/) | Logo and scenario drawing |

## Built with

Python, PyYAML, pytest, ruff and GitHub Actions.

## Limits

- One group. No sub-groups and no links between roles.
- No missions or goals. Roles are only checked by count, capability and
  compatibility.
- Design tries only the best few agents per short role, so a plan is
  shortest among those, not among all agents. It searches at most as
  deep as one transaction (4 changes).
- Competing requests are ordered by a fixed rule (most specialised
  first). The agents do not negotiate with each other for a role.
- The manager is central. Agents can decline a role a plan offers them,
  but they cannot make a counter-proposal.

## Next steps

- Let agents answer a role offer with a counter-proposal, such as another
  role they would take, not only yes or no.
- Add missions and goals, so that a role change can be judged by the
  work it leaves undone.
- Put Rolemesh behind [Regula](https://github.com/ahmad-bensalah/Regula),
  so that sanctions there trigger reorganisations here.
- Run the same scenario in JaCaMo with Moise, to compare with a reference
  platform.

## Context

Rolemesh is a personal project by Ahmed Bensalah, a Data Engineering
student at the Faculty of Sciences of Sfax. It follows
[Regula](https://github.com/ahmad-bensalah/Regula), which controls
interactions between agents; Rolemesh looks at how their organisation
can change.
