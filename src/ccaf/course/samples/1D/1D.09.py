"""1D.09 · Interruption Points and Review Workflows

Problem: A refund agent that runs every tool call straight through can send
money before anyone checks the decision, and a refund can't be recalled. Pausing
at the wrong point doesn't help: too early there is nothing concrete to review,
and if the paused run lives only in memory, the reviewer must answer at once or
the agent's work is lost when the process exits.

Solution: A human-in-the-loop agent. Every tool carries a risk level, and
read-only calls run at once. The agent pauses at the last safe point, just before
an irreversible tool call, saves its state and a reviewer handoff message to a
JSON file, then resumes from that file with the reviewer's decision: approve runs
the call, reject sends Claude the reviewer's note as an error. Review can be
synchronous (--sync) or asynchronous (save, exit, then --resume later).

Flow:
  Agent loop: call Claude -> run read-only tools now -> irreversible call? ↺
  Pause:      hold the call -> save state + handoff to JSON
  Review:     reviewer reads the handoff -> --sync answers now, or --resume later
  Resume:     reload the state -> approve runs it, reject sends the note -> loop continues

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json for the saved state, tempfile for where it lives.
import argparse  # --sync, --resume and --note
import json
import tempfile
from pathlib import Path  # the state file

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# A paused run lives in this file, so a later process can pick it up.
STATE_PATH = Path(tempfile.gettempdir()) / "1D.09-review.json"  # EXTERNAL STATE
# The customer's request, the shop's one order, and the refunds paid so far.
GOAL = "Order A-1001 arrived with a cracked frame. Please refund it in full."
ORDERS = {"A-1001": {"item": "city bike", "total": 640.00, "status": "delivered"}}
LEDGER: list[dict] = []

# Every tool carries a risk level. Only irreversible calls stop for review.
RISK = {"get_order": "read", "issue_refund": "irreversible"}
TOOLS = [
    # Read-only: runs at once, no review needed.
    {
        "name": "get_order",  # risk: read
        "description": "Look up an order by id, e.g. A-1001. Returns the item, "
        "total and delivery status. Use it before deciding on a refund.",
        "strict": True,  # Claude's input must match the schema exactly
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},  # the order to look up
            "required": ["order_id"],
            "additionalProperties": False,  # nothing else
        },
    },
    # Irreversible: the loop pauses for a human before this one runs.
    {
        "name": "issue_refund",  # risk: irreversible
        "description": "Refund money to the customer's card. Irreversible, so a "
        "human reviews it first. Put your justification in `reason`.",
        "strict": True,  # exact schema match here too
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}, "amount": {"type": "number"},
                           "reason": {"type": "string"}},  # reason goes into the handoff
            "required": ["order_id", "amount", "reason"],
            "additionalProperties": False,  # nothing else
        },
    },
]


# Runs a tool for real: at once for read-only tools, only after approval for the rest.
def execute(call: dict) -> dict:
    """Run one tool call ({"id", "name", "input"}) and build its tool_result."""
    name, args = call["name"], call["input"]
    print(f"  ran {name}({args})")
    # A known order: return its details.
    if name == "get_order" and args["order_id"] in ORDERS:
        content, failed = json.dumps(ORDERS[args["order_id"]]), False
    elif name == "issue_refund":  # only reached after a reviewer approved it
        LEDGER.append(args)  # the money moves here
        content, failed = f"Refunded ${args['amount']:.2f}.", False
    else:
        content, failed = f"Cannot run {name}({args}).", True  # unknown tool or order
    # Package the result for Claude; tool_use_id ties it to its call.
    return {"type": "tool_result", "tool_use_id": call["id"],
            "content": content, "is_error": failed}


# Steps 5-6: write everything needed to resume to disk, and show the reviewer a handoff.
def pause(messages: list[dict], results: list[dict], pending: list[dict]) -> None:
    """Save everything needed to resume, plus a HANDOFF message for the reviewer."""
    # The handoff: what was asked, what the agent wants to do and why, the risk, the options.
    lines = [f"Customer asked: {messages[0]['content']}"]
    for call in pending:
        lines += [f"About to run: {call['name']} {json.dumps(call['input'])}",  # what
                  f"Why the agent wants it: {call['input'].get('reason', 'not given')}",
                  "Risk: irreversible. Money leaves the shop and cannot be recalled."]
    lines.append("Options: approve, or reject with a note the agent will read.")
    # Step 5: the history, the results already run, the held calls, and the handoff.
    state = {"messages": messages, "results": results, "pending": pending,
             "handoff": "\n".join(lines)}
    STATE_PATH.write_text(json.dumps(state, indent=2))  # survives this process
    # Step 6: the reviewer reads the handoff.
    print(f"\nREVIEW NEEDED (state in {STATE_PATH})\n{state['handoff']}")


# ---------------------------------------------------------------- agent loop
def run(messages: list[dict]) -> str | None:
    """The agent loop. Returns the final answer, or None once paused for review."""
    while True:  # ↺ back to step 1 while no irreversible call comes up
        # Step 1: call Claude with the whole history.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, tools=TOOLS, messages=messages
        )
        # A refusal or a cut-off reply can't be trusted to carry on.
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        # Plain dicts, so the history can be written to JSON at an interruption.
        content = [b.model_dump(exclude_none=True) for b in response.content]
        messages.append({"role": "assistant", "content": content})
        # No tool asked for: this is the final answer.
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")

        # Sort this turn's tool calls: read-only ones run now, irreversible ones wait.
        results, pending = [], []  # tool_results so far / calls held for review
        for block in response.content:
            if block.type != "tool_use":
                continue  # text blocks need no action
            call = {"id": block.id, "name": block.name, "input": block.input}
            # Step 3: is this an irreversible call?
            if RISK.get(block.name) == "irreversible":
                # Step 4 (INTERRUPTION POINT): the last safe moment. Earlier, there is
                # nothing concrete to review; later, the money has already gone.
                pending.append(call)
            else:  # Step 2: read-only calls in the same turn run now
                results.append(execute(call))
        # Anything held? Save the state, hand off to the reviewer, and stop here.
        if pending:
            pause(messages, results, pending)  # steps 5-6
            return None
        messages.append({"role": "user", "content": results})  # ↺ step 1


# ---------------------------------------------------------------- resume
# Steps 8-10: pick up a paused run from the file, in this process or a later one.
def resume(state_path: Path, decision: str, note: str = "") -> str | None:
    """Reload the saved state, apply the reviewer's decision, continue the loop."""
    state = json.loads(state_path.read_text())  # Step 8: reload the state
    state_path.unlink()  # one decision per pause
    results = state["results"]  # read-only results from that turn, already run
    # Step 9: approve runs the held call; reject sends the note back as an error.
    for call in state["pending"]:
        if decision == "approve":
            results.append(execute(call))  # the refund runs now
        else:
            results.append({"type": "tool_result", "tool_use_id": call["id"],
                            "content": f"Reviewer declined: {note or 'no reason'}",
                            "is_error": True})  # Claude sees the call was refused
    # Step 10: all tool_results for that turn go back together, in one user message.
    return run(state["messages"] + [{"role": "user", "content": results}])


# ---------------------------------------------------------------- command line
# Start a new run, or resume a paused one; --sync reviews in this terminal.
if __name__ == "__main__":
    # Three flags: review now (--sync), or resume later with a decision and a note.
    parser = argparse.ArgumentParser(description="Refund agent with human review.")
    parser.add_argument("--sync", action="store_true", help="review now, here")
    parser.add_argument("--resume", choices=["approve", "reject"])  # the decision
    parser.add_argument("--note", default="", help="reviewer's note to the agent")
    args = parser.parse_args()
    # Resuming needs a paused run on disk.
    if args.resume and not STATE_PATH.exists():
        raise SystemExit("Nothing is waiting for review.")
    # Step 8 when resuming, step 1 when starting fresh. None means the run paused.
    answer = (resume(STATE_PATH, args.resume, args.note) if args.resume
              else run([{"role": "user", "content": GOAL}]))
    # Step 7 with --sync: ask the reviewer now, each time the agent pauses.
    while answer is None and args.sync:  # SYNC: the reviewer decides right now
        decision = input("\napprove or reject? ").strip().lower()
        note = "" if decision == "approve" else input("note for the agent: ")
        answer = resume(STATE_PATH, decision, note)  # steps 8-10
    # Step 7 without --sync: exit, and say how to resume later.
    if answer is None:  # ASYNC: the state is on disk; any later process can resume
        print("\nResume with:  python 1D.09.py --resume approve")
        print('         or:  python 1D.09.py --resume reject --note "why"')
    else:
        print(f"\n{answer}")  # the agent finished
