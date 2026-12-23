"""
E1.2 · The agentic loop: stop_reason decides what happens next
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - "tool_use" means Claude is waiting: run the tools, send the results,
    call Claude again.
  - "end_turn" means Claude has finished: show the answer.
  - Every tool_use block needs a tool_result with its id, all in ONE
    user message.
  - Any other stop_reason is not an answer, and its tool calls must not
    run: the input may be cut off.

KEY IDEAS
  - The API remembers nothing between calls. The messages list is the
    agent's memory, and the loop sends all of it every round.
  - Distractor: "stop when the reply contains text, or says 'task
    complete'". Wrong: Claude can write either and still call a tool in
    the same reply.
  - Distractor: "treat every reply that isn't tool_use as finished".
    Wrong: a reply cut off by max_tokens would reach the employee as if
    it were complete.
  - Distractor: "end the loop after five rounds". Wrong as the way to
    finish: a round limit is a safety net, and may stop a run that still
    has work to do.

RUN
  python -m agent.loop          scripted replies, no key needed
  python -m agent.loop --live   real Claude (key in .env)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agent.prompts import SYSTEM
from claude_env import MODEL
from mcp_server.errors import read_result
from mcp_server.tools import TOOLS, for_claude

CLAUDE_TOOLS = for_claude(TOOLS)
MAX_ROUNDS = 12  # safety net only: stop_reason is what ends a normal run


@dataclass
class Run:
    """What one run did. `calls` is the record to check, instead of trusting the answer's wording."""
    stop_reason: str = "round_limit"
    answer: str = ""
    calls: list[dict] = field(default_factory=list)


def quiet(line: str) -> None:
    """The default log: say nothing."""


def run_agent(client, messages: list[dict], call_tool, log=quiet) -> Run:
    """The loop. call_tool(name, input) returns {"content": [...], "isError": bool}, as an MCP server does.
    `messages` grows as it runs, so the caller can add a message and continue."""
    run = Run()
    # Step 1: Send the conversation and the tool list. The API remembers nothing between calls, so every
    # round sends the whole history again.
    log(f"[1] employee: {messages[-1]['content']}")
    for round_no in range(1, MAX_ROUNDS + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM,
                                          tools=CLAUDE_TOOLS, messages=messages)

        # Step 2: Read stop_reason first. Text proves nothing: Claude often writes a sentence and calls
        # a tool in the same reply.
        reason = response.stop_reason
        words = "".join(b.text for b in response.content if b.type == "text")
        log(f"[2] round {round_no}: {reason}" + (", with text" if words else ""))

        if reason == "tool_use":
            # Step 3: Run every tool in the reply. Each result carries the id of the call it answers;
            # leaving one out makes the next request fail with a 400.
            results = []
            for block in (b for b in response.content if b.type == "tool_use"):
                result = call_tool(block.name, block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})
                run.calls.append({"name": block.name, "input": block.input,
                                  "output": read_result(result), "failed": result["isError"]})
                log(f"[3]   {block.name} {' '.join(str(v) for v in block.input.values())}")

            # Step 4: Add Claude's reply unchanged, then all the results in ONE user message, and go round
            # again. Splitting the results over several messages teaches Claude to stop asking in parallel.
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": results})
            log(f"[4]   {len(results)} result(s) sent back")
            continue

        if reason == "end_turn":
            # Step 5: Claude has finished. This is the only branch that returns an answer.
            messages.append({"role": "assistant", "content": response.content})
            run.stop_reason, run.answer = reason, words
            log(f"[5] answer: {words}")
            return run

        # Step 6: max_tokens, refusal, schema_enforcement_failed...: no answer, and no tool is run, because
        # a cut-off call can look valid and still be wrong. The caller sees the reason and decides.
        run.stop_reason = reason
        log(f"[6] unfinished ({reason}): no tool run, no answer")
        return run
    return run


def main() -> None:
    from agent.wiring import agent_tools
    from backend import expenses
    from claude_env import ScriptedClient, get_client
    from demo import loop_replies
    from demo.checks import check
    from explain import explained

    say = explained({
        1: "The API remembers nothing between calls, so every round sends the whole conversation and the tool list again.",
        2: "stop_reason decides, not the text: Claude can write a sentence and still ask for tools in the same reply.",
        3: "tool_use means Claude is waiting. Run every tool it asked for, and give each result the id of its call.",
        4: "All results go back in one message. Split over several, they teach Claude to stop asking for tools together.",
        5: "Only end_turn means that Claude has finished, so only here does the loop return an answer.",
        6: "Any other stop_reason is not an answer. A call that was cut off can look valid, so no tool is run.",
    })
    messages = [{"role": "user", "content": loop_replies.REQUEST}]
    run = run_agent(get_client(loop_replies.SCRIPT), messages, agent_tools(), log=say)
    paid = {p["expense_id"] for p in expenses.PAYMENTS}

    print("\nA cut-off reply (always scripted, also with --live):")
    expenses.reset()
    cut_off = [{"role": "user", "content": loop_replies.CUT_OFF_REQUEST}]
    cut = run_agent(ScriptedClient(loop_replies.CUT_OFF), cut_off, agent_tools(), log=say)

    print()
    asked = [b.id for m in messages if m["role"] == "assistant" for b in m["content"] if b.type == "tool_use"]
    answered = [r["tool_use_id"] for m in messages[1:] if m["role"] == "user" for r in m["content"]]
    check("tool_use: tools ran and the loop went on", len(run.calls) > 0 and paid == {"EX-204", "EX-220"})
    check("every tool call got a result with its id", asked == answered)
    check("end_turn: the loop ended with an answer", run.stop_reason == "end_turn" and bool(run.answer))
    check("max_tokens: nothing paid, no answer shown",
          cut.stop_reason == "max_tokens" and not cut.answer and not expenses.PAYMENTS)


if __name__ == "__main__":
    main()
