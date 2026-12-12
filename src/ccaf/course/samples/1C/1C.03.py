"""1C.03 · Multi Agent Topology and Selection

Problem: Agents can be wired together as a hub with spokes, a pipeline, peers on
a shared blackboard or an evaluator-optimizer loop. Picking the wiring by habit
instead of by how data flows through the task gives the wrong shape, such as a
pipeline for parts that could run independently, or a multi-agent system for a
job one agent could do.

Solution: Four topologies and one hybrid as small skeletons over a stub agent, then
a decision framework that picks a topology from how data flows through the task:
independent parts, strict stages, shared state or a quality bar a critic can
check. Several fits give a hybrid; none gives a single agent. The stub is
deterministic, so each topology's shape shows up directly in its output.

Flow:
  Topologies: hub and spokes -> pipeline stages -> peers on one board -> critic loop on a draft
  Hybrid:     hub with plain spokes -> one spoke is a pipeline
  Choose:     describe the data flow -> match needs to topologies -> one, hybrid or single agent

Run: python 1C.03.py (offline, standard library only).
"""

# Standard library only: Callable types an agent; dataclass describes a task profile.
from collections.abc import Callable
from dataclasses import dataclass

# An agent, for this sketch: text in, text out.
Agent = Callable[[str], str]


# Every topology below calls its agents through this one function.
def call(role: str, text: str) -> str:
    """Stub agent: no API, same answer every time. A real system calls Claude here."""
    if role == "evaluator":  # the stub critic passes a draft once it is revised twice
        return "PASS" if text.count("optimizer") >= 2 else "needs sources"
    return f"{role}[{text}]"  # wraps its input, so the output shows who touched it


# Makes an Agent for one role, so a topology can hold a list of them.
def agent(role: str) -> Agent:
    return lambda text: call(role, text)


# For independent parts: every worker gets the same task, the hub combines results.
def hub_and_spoke(task: str, workers: list[Agent]) -> str:
    # Step 1, HUB-AND-SPOKE: the hub fans out, spokes work alone, the hub merges.
    return call("hub", " + ".join(worker(task) for worker in workers))


# For strict stages: each agent's output is the next agent's input.
def pipeline(task: str, stages: list[Agent]) -> str:
    # Step 2, PIPELINE: each stage transforms the previous stage's output.
    for stage in stages:
        task = stage(task)
    return task  # the last stage's output


# For shared, evolving state: peers take turns posting to one board.
def peer_to_peer(task: str, peers: list[str], rounds: int) -> list[str]:
    # Step 3, PEER-TO-PEER: no hub. Peers read and write one shared blackboard.
    board = [task]  # the blackboard starts with the task
    for r in range(1, rounds + 1):
        for peer in peers:
            board.append(call(peer, f"round {r}, read {len(board)} posts"))  # sees all
    return board


# For a quality bar a critic can check: draft, critique, revise, within a round limit.
def evaluator_optimizer(task: str, max_rounds: int = 4) -> tuple[str, int]:
    # Step 4, EVALUATOR-OPTIMIZER: draft, check against clear criteria, revise, repeat.
    draft = call("generator", task)  # the first draft
    for round_no in range(1, max_rounds + 1):
        verdict = call("evaluator", draft)  # the critic checks the draft
        if verdict == "PASS":
            return draft, round_no  # good enough: stop early
        draft = call("optimizer", f"{draft} | fix: {verdict}")  # revise against the critique
    return draft, max_rounds  # bounded: stop even if the bar is never met


# Topologies compose: here, a hub whose spokes are not all single agents.
def hybrid(task: str) -> str:
    # HYBRID: a hub whose regulation spoke is itself a pipeline.
    # Step 6: the regulation spoke runs two stages: collect, then legal-check.
    def regulation(text: str) -> str:
        return pipeline(text, [agent("collector"), agent("legal-check")])

    # Step 5: the hub fans out to two plain spokes and the pipeline spoke.
    return hub_and_spoke(task, [agent("pricing"), agent("demand"), regulation])


# A task's data-flow profile: the input to the decision framework.
@dataclass(frozen=True)
class Profile:
    """How data moves through a task. Each property points at one topology."""

    independent_parts: bool = False  # parallel subtasks with no shared state
    staged: bool = False  # strict stage-to-stage transformation
    shared_state: bool = False  # agents negotiate or share evolving state
    quality_bar: bool = False  # clear criteria a critic can check


# Picks a topology from the profile: one fit, a hybrid of several, or none at all.
def choose_topology(p: Profile) -> str:
    # Step 8, DECISION FRAMEWORK: match the topology to the task's data flow.
    fits = [name for name, needed in (
        ("hub-and-spoke", p.independent_parts),  # parallel parts
        ("pipeline", p.staged),  # strict stages
        ("peer-to-peer", p.shared_state),  # shared, evolving state
        ("evaluator-optimizer", p.quality_bar),  # a checkable quality bar
    ) if needed]
    # Step 9: no fit needs no multi-agent system; several fits make a hybrid.
    if not fits:
        return "single agent (no multi-agent topology needed)"
    return fits[0] if len(fits) == 1 else "hybrid: " + " + ".join(fits)


# Run each skeleton on a sample task, then let the framework choose for six tasks.
if __name__ == "__main__":
    task = "e-bike brief"  # the same task for every skeleton
    # Steps 1-2: the output's nesting shows each topology's shape.
    print("hub-and-spoke: ", hub_and_spoke(task, [agent("pricing"), agent("demand")]))
    print("pipeline:      ", pipeline(task, [agent("research"), agent("draft"),
                                             agent("edit")]))
    print("peer-to-peer:")  # Step 3: two peers, two rounds, one board
    for post in peer_to_peer("agree a launch price", ["buyer", "seller"], rounds=2):
        print("   ", post)
    draft, rounds = evaluator_optimizer("ad copy")  # Step 4
    print(f"evaluator-optimizer ({rounds} rounds): {draft}")
    print("hybrid:        ", hybrid(task))  # Steps 5-6

    print("\nchoose_topology:")
    # Step 7: six tasks, each described only by how its data flows.
    profiles = {
        "compare three competitors": Profile(independent_parts=True),  # -> hub-and-spoke
        "extract -> clean -> summarize": Profile(staged=True),  # -> pipeline
        "buyer and seller agree a price": Profile(shared_state=True),  # -> peer-to-peer
        "ad copy that must pass brand rules": Profile(quality_bar=True),
        "market brief with a legal review chain": Profile(independent_parts=True,
                                                          staged=True),  # -> hybrid
        "answer one FAQ": Profile(),  # -> single agent
    }
    for name, profile in profiles.items():  # Steps 8-9 for each task
        print(f"  {name:40} -> {choose_topology(profile)}")
