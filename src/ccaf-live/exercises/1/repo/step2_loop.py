"""
E1.2 · The agentic loop: stop_reason decides what happens next
Exercise 1 · Build a Multi-Tool Agent with Escalation Logic

WHAT THE EXAM TESTS
  - "tool_use" means Claude is waiting: run the tools, send the results, call Claude again.
  - "end_turn" means Claude has finished: show the answer.
  - Any other stop_reason is not an answer, and its tool calls must not run: the input may be cut off.

EXAM TRAP
  Treating every reply that isn't "tool_use" as finished. A reply cut off by max_tokens would then reach
  the employee as if it were complete.

RUN
  python step2_loop.py          scripted replies, no key needed
  python step2_loop.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import expenses
from claude_env import MODEL, ScriptedClient, get_client, reply, text, tool_use
from step1_tools import TOOLS, check, for_claude

SYSTEM = (f"You help employee {expenses.ME} with their expense claims. Take facts from the tools, never from memory. "
          "Act on clear requests without asking again. Answer in plain sentences, briefly.")
STRICT_TOOLS = [{**t, "strict": True} for t in for_claude(TOOLS)]  # strict: inputs must match the schema
MAX_ROUNDS = 12  # safety net only: stop_reason is what ends a normal run


@dataclass
class Run:
    """What one run did. `calls` is the record later steps check, instead of trusting the answer's wording."""
    stop_reason: str = "round_limit"
    answer: str = ""
    calls: list[dict] = field(default_factory=list)


def say(line: str) -> None:
    """Print only when this page is the one being run. Later steps import the loop and print their own."""
    if __name__ == "__main__":
        print(line)


def execute(name: str, args: dict) -> tuple[dict, bool]:
    """Run one tool. Returns (output, failed). Step 3 replaces this with structured errors."""
    try:
        return expenses.TOOL_FUNCS[name](**args), False
    except Exception as exc:  # noqa: BLE001 - a failed tool is news for Claude, not a crash
        return {"error": str(exc)}, True


def run_agent(client, messages: list[dict], execute=execute, system: str = SYSTEM) -> Run:
    """The loop. `messages` grows as it runs, so the caller can add a message and continue."""
    run = Run()
    # Step 1: Send the conversation and the tool list. The API remembers nothing between calls, so every
    # round sends the whole history again.
    say(f"[1] employee: {messages[-1]['content']}")
    for round_no in range(1, MAX_ROUNDS + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=STRICT_TOOLS, messages=messages)

        # Step 2: Read stop_reason first. Text proves nothing: Claude often writes a sentence and calls
        # a tool in the same reply.
        reason = response.stop_reason
        words = "".join(b.text for b in response.content if b.type == "text")
        say(f"[2] round {round_no}: {reason}" + (", with text" if words else ""))

        if reason == "tool_use":
            # Step 3: Run every tool in the reply. Each result carries the id of the call it answers;
            # leaving one out makes the next request fail with a 400.
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    output, failed = execute(block.name, block.input)
                    run.calls.append({"name": block.name, "input": block.input, "output": output, "failed": failed})
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(output), "is_error": failed})
                    say(f"[3]   {block.name} {' '.join(str(v) for v in block.input.values())}")

            # Step 4: Add Claude's reply unchanged, then all the results in ONE user message, and go round
            # again. Splitting the results over several messages teaches Claude to stop asking in parallel.
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": results})
            say(f"[4]   {len(results)} result(s) sent back")
            continue

        if reason == "end_turn":
            # Step 5: Claude has finished. This is the only branch that returns an answer.
            messages.append({"role": "assistant", "content": response.content})
            run.stop_reason, run.answer = reason, words
            say(f"[5] answer: {words}")
            return run

        # Step 6: max_tokens, refusal, schema_enforcement_failed...: no answer, and no tool is run, because
        # a cut-off call can look valid and still be wrong. The caller sees the reason and decides.
        run.stop_reason = reason
        say(f"[6] unfinished ({reason}): no tool run, no answer")
        return run
    return run


REQUEST = "Please pay back my claims EX-204 and EX-220."
SCRIPT = [
    reply("tool_use", text("I'll check both claims first."),
          tool_use("t1", "get_expense", {"expense_id": "EX-204"}), tool_use("t2", "get_expense", {"expense_id": "EX-220"})),
    reply("tool_use", tool_use("t3", "approve_reimbursement", {"expense_id": "EX-204", "amount": 84.5}),
          tool_use("t4", "approve_reimbursement", {"expense_id": "EX-220", "amount": 500.0})),
    reply("end_turn", text("Both are paid: EX-204 for $84.50 and EX-220 for $500.00.")),
]
# A reply that ran out of tokens in the middle of a tool call.
CUT_OFF = [reply("max_tokens", text("Paying it now."), tool_use("t9", "approve_reimbursement", {"expense_id": "EX-204"}))]


def main() -> None:
    messages = [{"role": "user", "content": REQUEST}]
    run = run_agent(get_client(SCRIPT), messages)
    paid = {p["expense_id"] for p in expenses.PAYMENTS}

    print("\nA cut-off reply (always scripted, also with --live):")
    expenses.reset()
    cut = run_agent(ScriptedClient(CUT_OFF), [{"role": "user", "content": "Please pay back EX-204."}])

    print()
    asked = [b.id for m in messages if m["role"] == "assistant" for b in m["content"] if b.type == "tool_use"]
    answered = [r["tool_use_id"] for m in messages[1:] if m["role"] == "user" for r in m["content"]]
    check("tool_use: tools ran and the loop went on", len(run.calls) > 0 and paid == {"EX-204", "EX-220"})
    check("every tool call got a result with its id", asked == answered)
    check("end_turn: the loop ended with an answer", run.stop_reason == "end_turn" and bool(run.answer))
    check("max_tokens: nothing paid, no answer shown", cut.stop_reason == "max_tokens" and not cut.answer and not expenses.PAYMENTS)


if __name__ == "__main__":
    main()
