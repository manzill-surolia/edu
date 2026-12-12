"""5B.03 · Where to Catch the Error — Local or Up the Stack

Problem: A coordinator builds a quarterly report from three subagents (sales, fx
and costs), which hit timeouts, rate limits and a revoked ledger permission.
Catching errors in the wrong place breaks the report either way. A subagent
that swallows what it can't fix causes silent corruption: unreadable costs turn
into costs of 0. Propagating every blip makes the coordinator thrash, restarting
the whole report each time.

Solution: A deliberate propagation boundary retries transient faults inside the
subagent, within a retry budget, and sends everything else up with context (the
agent, the error and the number of attempts). The coordinator knows the task, so
it decides what the failure means: here it reports revenue and marks the margin
unavailable. The same faults run through all three handlers, and structured logs
show where each error was caught.

Flow:
  Subagent:    call the subagent -> transient fault? -> log and retry within budget ↺
  Boundary:    permanent fault or budget spent -> propagate with context
  Coordinator: ask for revenue and costs -> catch the propagated fault -> report without margin
  Compare:     same faults, three handlers -> print report, calls and restarts

Run: python 5B.03.py (offline, standard library only).
"""

# Standard library: json prints each log event as one structured line.
import json

# Counters that make thrash visible, and the retries a subagent may spend.
CALLS = {"n": 0, "restarts": 0}  # to make thrash visible
RETRY_BUDGET = 4  # attempts per subagent call before giving up


# A fault where trying the same call again may work.
class TransientError(Exception):  # timeouts, rate limits: the same call may work
    pass


# A fault that no number of retries will fix.
class PermanentError(Exception):  # permissions, bad input: retrying cannot help
    pass


# What crosses the boundary: the error, plus who raised it and how many tries it took.
class Propagated(Exception):
    """What crosses the boundary: the error plus the context the coordinator needs."""

    # Keep the agent's name, the original error and the attempt count.
    def __init__(self, agent: str, error: Exception, attempts: int) -> None:
        super().__init__(f"{agent}: {error}")
        self.agent, self.error, self.attempts = agent, error, attempts


# STRUCTURED LOG: one JSON line per event, so it's clear where each error was caught.
def log(**event) -> None:
    print("    " + json.dumps(event))


# Builds a fake subagent from a script of faults, so every run sees the same failures.
def scripted(name: str, faults: list[Exception], result: float):
    """A fake subagent: it raises its scripted faults in order, then succeeds."""
    pending = list(faults)  # faults still to raise, in order

    # The subagent itself: count the call, then raise the next fault or return.
    def agent() -> float:
        CALLS["n"] += 1  # every call counts, failed ones included
        if pending:
            raise pending.pop(0)
        return result
    agent.__name__ = name  # the name shows up in the logs
    return agent


# The three subagents of one report, each with its scripted faults.
def agents() -> dict:
    return {
        "sales": scripted("sales", [TransientError("timeout")] * 3, 1_250_000),  # 3 blips
        "fx": scripted("fx", [TransientError("429 rate limited")] * 2, 1.08),  # 2 blips
        "costs": scripted("costs", [PermanentError("403: ledger access revoked")],
                          980_000),  # a permission fault: retrying can't fix it
    }


# ANTI-PATTERN 1: the subagent retries blips, then hides anything else behind a 0.
def swallow(agent) -> float:
    """ANTI-PATTERN 1: retry transient faults, then hide what can't be fixed."""
    for _ in range(RETRY_BUDGET):
        try:
            return agent()  # success ends the loop
        except TransientError:
            continue  # retry the blip
        except Exception as e:
            # The permanent fault is logged down here and goes no further.
            log(agent=agent.__name__, caught_at="subagent", error=str(e),
                action="return 0")
            break
    return 0  # SILENT CORRUPTION: "could not read" now looks like "costs were 0"


# ANTI-PATTERN 2: every error, even a blip, goes straight up to the coordinator.
def propagate_everything(agent) -> float:
    """ANTI-PATTERN 2: no local handling at all."""
    try:
        return agent()
    except Exception as e:
        raise Propagated(agent.__name__, e, attempts=1) from e  # even a timeout goes up


# THE BOUNDARY: the subagent fixes what it can (blips) and sends up what it can't.
def boundary(agent) -> float:
    """THE BOUNDARY: fix transient faults here; send everything else up."""
    for attempt in range(1, RETRY_BUDGET + 1):  # Step 3: retry within the budget ↺
        try:
            return agent()  # Step 1: call the subagent
        except TransientError as e:
            # Step 2: a transient fault is handled here: log it and try again.
            log(agent=agent.__name__, caught_at="subagent", error=str(e),
                action="retry", attempt=attempt)
        except PermanentError as e:
            # Step 4: a permanent fault can't be fixed here, so it goes up...
            log(agent=agent.__name__, caught_at="subagent", error=str(e),
                action="propagate")
            # Step 5: ...with context: which agent, which error, how many attempts.
            raise Propagated(agent.__name__, e, attempt) from e
    # Steps 4-5: RETRY BUDGET spent: now it is the coordinator's problem, with the count.
    raise Propagated(agent.__name__, TransientError("retry budget spent"),
                     RETRY_BUDGET)


# The coordinator. call is the error-handling style under test (one of the three).
def coordinator(call, max_restarts: int = 5) -> str:
    """It knows the task, so it decides what a failure means for the report."""
    team = agents()  # fresh subagents with their scripted faults
    for restart in range(max_restarts + 1):  # each pass rebuilds the report from scratch
        try:
            # Step 6: revenue first, then costs, both converted with the fx rate.
            revenue = call(team["sales"]) * call(team["fx"])
            try:
                costs = call(team["costs"]) * call(team["fx"])  # the ledger is unreadable
            except Propagated as p:
                # A propagated blip goes to the outer handler, which restarts the report.
                if isinstance(p.error, TransientError):
                    raise
                # Step 7: a permanent fault arrived with context; log where it was caught.
                log(agent=p.agent, caught_at="coordinator", error=str(p.error),
                    action="degrade: report without margin", attempts=p.attempts)
                # Step 8: degrade: report the revenue and say the margin is unavailable.
                return f"revenue EUR {revenue:,.0f}; margin UNAVAILABLE ({p.error})"
            return f"revenue EUR {revenue:,.0f}; margin EUR {revenue - costs:,.0f}"  # full
        except Propagated as p:
            # THRASH: a blip one level down restarts all the work up here.
            CALLS["restarts"] += 1
            log(agent=p.agent, caught_at="coordinator", error=str(p.error),
                action="restart the report", restart=restart + 1)
    return "FAILED after restarts"  # gave up after max_restarts


# Step 9: run the same faults through all three handlers and compare.
if __name__ == "__main__":
    for title, call in (("1. swallow what can't be fixed", swallow),  # the three styles
                        ("2. propagate every error", propagate_everything),
                        ("3. deliberate boundary", boundary)):
        CALLS.update(n=0, restarts=0)  # reset the counters for each handler
        print(f"\n{title}")
        report = coordinator(call)
        # Step 10: the report, and how much work it took to get it.
        print(f"  => {report}")
        print(f"  [{CALLS['n']} subagent calls, {CALLS['restarts']} restarts]")
    # What the three runs show.
    print("\n1 reports a margin that never existed. 2 gets the right answer, but it")
    print("restarts the report for every blip. 3 fixes blips where they happen and")
    print("sends the permission fault to the coordinator, which can decide about it.")
