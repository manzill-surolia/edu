"""The agentic loop: stop_reason decides what happens next.

Claude asks for tools, the loop runs them and sends the results back.
  - It returns an answer only on end_turn.
  - Any other stop_reason ends it with no answer and no tool run.

Run:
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
    """The loop.

    call_tool(name, input) returns {"content": [...], "isError": bool},
    as an MCP server does.
    `messages` grows as it runs, so the caller can add one and continue.
    """
    run = Run()

    #   Good practice: Send the full message history, the system prompt and the tools on every Messages API call, because the API keeps no memory between requests.

    #   Bad practice: Sending only the newest message or tool result: Claude loses the first question and the earlier results, and answers something else or asks again.

    # Step 1:

    log(f"[1] employee: {messages[-1]['content']}")
    # MAX_ROUNDS (12) is only a safety net; stop_reason, read in Step 2, is what ends a normal run.
    for round_no in range(1, MAX_ROUNDS + 1):
        # client.messages.create(..., system=SYSTEM, tools=CLAUDE_TOOLS, messages=messages) sends the whole conversation again.
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM,
                                          tools=CLAUDE_TOOLS, messages=messages)

        #   Good practice: Decide the loop's next move from stop_reason, never from the text, because one reply can hold both text and a tool_use block.

        #   Bad practice: Stopping when the reply has text, or looking for words like "done": the loop ends on "Let me look that up." and the tool call never runs.

        # Step 2:

        reason = response.stop_reason
        # The text blocks are joined only to log them and, on end_turn, to return them; they never decide whether the loop goes on.
        words = "".join(b.text for b in response.content if b.type == "text")
        log(f"[2] round {round_no}: {reason}" + (", with text" if words else ""))

        if reason == "tool_use":
            #   Good practice: Run every tool_use block in the reply and answer each with a tool_result carrying its tool_use_id, because Claude may ask for several tools at once.

            #   Bad practice: Running only the first tool call of a reply: the others get no tool_result, and the API refuses the next request.

            # Step 3:

            results = []
            # Every tool_use block of the reply runs, in order; call_tool(block.name, block.input) returns MCP's {"content": [...], "isError": bool}.
            for block in (b for b in response.content if b.type == "tool_use"):
                result = call_tool(block.name, block.input)
                # The tool_result carries block.id, so Claude knows which call each answer belongs to; is_error tells it the call failed.
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})
                # run.calls records the name, the input, read_result(result) and whether it failed: the record a check reads instead of the answer's wording.
                run.calls.append({"name": block.name, "input": block.input,
                                  "output": read_result(result), "failed": result["isError"]})
                log(f"[3]   {block.name} {' '.join(str(v) for v in block.input.values())}")

            #   Good practice: Append Claude's reply unchanged, then one user message with all its tool_results, so every tool_use is answered in the very next message.

            #   Bad practice: Sending each tool_result in a user message of its own: that history teaches Claude to stop asking for several tools at once, so each round does less.

            # Step 4:

            messages.append({"role": "assistant", "content": response.content})
            # One user message with all the results answers every call of that reply.
            messages.append({"role": "user", "content": results})
            log(f"[4]   {len(results)} result(s) sent back")
            # continue goes back to Step 1, which sends the longer conversation.
            continue

        if reason == "end_turn":
            #   Good practice: Treat a reply as the final answer only when stop_reason is end_turn, and keep that reply in the history so the conversation can go on.

            #   Bad practice: Showing the user the first text Claude writes: a note like "Let me check that claim" becomes the answer, and the work stops half done.

            # Step 5:

            messages.append({"role": "assistant", "content": response.content})
            # Run(stop_reason, answer, calls) is what the caller gets: here with stop_reason "end_turn" and the text as the answer.
            run.stop_reason, run.answer = reason, words
            log(f"[5] answer: {words}")
            return run

        #   Good practice: Handle every other stop_reason, such as max_tokens or refusal, by running no tool and showing no answer; then code decides to retry, raise max_tokens or report.

        #   Bad practice: Treating max_tokens like end_turn or tool_use: the half text of a cut-off reply reaches the user, or a half-written tool call runs.

        # Step 6:

        run.stop_reason = reason
        log(f"[6] unfinished ({reason}): no tool run, no answer")
        # Return now: no tool of this reply runs, and run.answer stays empty.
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
