"""1C.01 · The Orchestrator Role — Directing, Delegating, and Aggregating

Problem: A research goal such as an e-bike market brief (demand, prices,
regulation) handled by one agent piles every topic into one growing context with
nothing bounding each piece of work, and when one piece fails, the whole run
crashes or the hole is quietly filled with guesses.

Solution: The orchestrator splits a research goal into bounded subtasks (a goal, a
scope limit and an expected output each), delegates each one to a subagent that
starts with a fresh context, then aggregates the results into one brief. Every
delegation is logged, and a failed subagent becomes a reported gap, not a crash.

Flow:
  Direct:    research goal -> Claude splits it into bounded subtasks
  Delegate:  next subtask -> fresh-context subagent -> log the outcome ↺
  Aggregate: results and gaps -> one brief with a Gaps section

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json reads the plan, logging records each delegation, time times it.
import json
import logging
import time

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# One model and one client for the orchestrator and every subagent.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment

# OBSERVABILITY: a timestamped logger, so every delegation leaves a trace.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("orchestrator")

# BOUNDED SUBTASKS: each one has a goal, a scope limit and an expected output.
PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "subtasks": {  # the plan is a list of subtasks
            "type": "array",
            "items": {  # one subtask
                "type": "object",
                "properties": {
                    "id": {"type": "string"},  # a short name for logs and the brief
                    "goal": {"type": "string"},  # one narrow goal
                    "scope_limit": {"type": "string"},  # what is out of bounds
                    "expected_output": {"type": "string"},  # what to send back
                },
                "required": ["id", "goal", "scope_limit", "expected_output"],  # all four
                "additionalProperties": False,  # no other fields
            },
        }
    },
    "required": ["subtasks"],  # the list is always there
    "additionalProperties": False,
}


# A response is a list of content blocks; keep only the text.
def text_of(response: anthropic.types.Message) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


# DIRECTING: one structured call turns the goal into a plan of bounded subtasks.
def decompose(goal: str) -> list[dict]:
    # Step 2: the orchestrator plans; it doesn't do the research itself.
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        # The system prompt asks for 2-4 independent subtasks, each with its bounds.
        system="You are the orchestrator of a research team. Split the goal into 2-4 "
        "independent subtasks. Give each a short id, one narrow goal, a scope limit "
        "(what is out of bounds) and the exact output you expect back.",
        # Structured output: the reply always matches PLAN_SCHEMA.
        output_config={"format": {"type": "json_schema", "schema": PLAN_SCHEMA}},
        messages=[{"role": "user", "content": goal}],
    )
    # A plan cut off mid-way can't be trusted, so stop.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"planning stopped early: {response.stop_reason}")
    return json.loads(text_of(response))["subtasks"][:4]  # cap the fan-out in code


# DELEGATING: runs one subagent on one subtask, in a fresh context of its own.
def delegate(subtask: dict) -> dict:
    """Run one subagent. Returns a record of the outcome and never raises."""
    record = {"id": subtask["id"], "status": "ok", "result": ""}  # filled in below
    tokens, started = 0, time.perf_counter()  # for the log line
    try:
        # Step 4, CONTEXT ISOLATION: a fresh messages list and its own system prompt.
        # The subagent sees its subtask only, never the orchestrator's history.
        response = client.messages.create(  # a brand-new conversation
            model=MODEL,
            max_tokens=16000,
            system="You are a research subagent. Do only the task you are given. "
            f"Scope limit: {subtask['scope_limit']}",  # the subtask's bounds
            messages=[{
                "role": "user",
                "content": f"Task: {subtask['goal']}\n"
                f"Return: {subtask['expected_output']}",  # what to send back
            }],
        )
        tokens = response.usage.input_tokens + response.usage.output_tokens  # for the log
        result = text_of(response).strip()  # the subagent's answer
        # A cut-off or empty answer is recorded as an invalid result.
        if response.stop_reason != "end_turn" or not result:
            record["status"] = f"invalid result (stop_reason={response.stop_reason})"
        else:
            record["result"] = result  # a usable result
    # API failures become a status in the record, never an exception for the caller.
    except anthropic.APIStatusError as e:
        record["status"] = f"API error {e.status_code}"
    except anthropic.APIConnectionError:  # the request never reached the API
        record["status"] = "connection error"
    # Step 5, OBSERVABILITY: one log line per delegation, whether it worked or not.
    log.info("subtask=%s status=%r tokens=%d latency=%.1fs", record["id"],
             record["status"], tokens, time.perf_counter() - started)
    return record


# AGGREGATING: one call combines the results, with every failure listed as a gap.
def aggregate(goal: str, records: list[dict]) -> str:
    # Step 6: failed subtasks go in as explicit gaps, never silently dropped.
    findings = "\n\n".join(
        f"[{r['id']}] {r['result']}" if r["status"] == "ok"  # a success: its result
        else f"[{r['id']}] GAP: no result ({r['status']})"  # a failure: a named gap
        for r in records
    )
    # Step 7: write the brief, ending with a Gaps section.
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        # The system prompt keeps every gap visible and forbids filling it with guesses.
        system="Combine the subagent findings into one brief. End with a 'Gaps' "
        "section that lists every GAP, or says none. Never fill a gap with guesses.",
        messages=[{"role": "user", "content": f"Goal: {goal}\n\n{findings}"}],  # all in
    )
    # A brief cut off mid-way would hide the Gaps section, so stop.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"synthesis stopped early: {response.stop_reason}")
    return text_of(response)


# The orchestrator's whole job: direct, delegate, aggregate.
def orchestrate(goal: str) -> str:
    subtasks = decompose(goal)  # Step 2: the goal becomes bounded subtasks
    # Show the plan: each subtask with its scope limit.
    for t in subtasks:
        print(f"  {t['id']}: {t['goal']}  (scope: {t['scope_limit']})")
    # Steps 3-5, DELEGATING: one subagent per subtask. The subtasks are independent,
    # so these calls could run in parallel.
    records = [delegate(t) for t in subtasks]
    return aggregate(goal, records)  # Steps 6-7


# Step 1: one research goal goes in when the file is run directly.
if __name__ == "__main__":
    print(orchestrate("E-bike market brief for Germany: demand, prices, regulation."))
