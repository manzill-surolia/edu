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
    # Step 1: Begin by sending requests to Claude: the whole conversation and the tool list, every round.
    #
    #   The API remembers nothing between calls: it reads each request as if for the first time. If round 3 sent only the newest tool result, Claude would no longer know that the employee asked about EX-204 at all.
    #
    #   Good practice: Send the full message history, the system prompt and the tools on every Messages API call, because the API keeps no memory between requests.
    #   Bad practice: Sending only the newest message or tool result: Claude loses the first question and the earlier results, and answers something else or asks again.
    #
    #   So the loop keeps one growing messages list and sends all of it, with the system prompt and the four tools, at the start of every round: run_agent(client, messages, call_tool, log) runs the loop.
    # log(...) shows the employee's newest message, messages[-1], once before the first round.
    log(f"[1] employee: {messages[-1]['content']}")
    # MAX_ROUNDS (12) is only a safety net; stop_reason, read in Step 2, is what ends a normal run.
    for round_no in range(1, MAX_ROUNDS + 1):
        # client.messages.create(..., system=SYSTEM, tools=CLAUDE_TOOLS, messages=messages) sends the whole conversation again.
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM,
                                          tools=CLAUDE_TOOLS, messages=messages)

        # Step 2: Check stop_reason to determine whether to continue tool execution or present the final response.
        #
        #   A reply can hold text and a tool call together, for example "Let me look that up." followed by a call to get_expense. A loop that took any text as the answer would stop before the look-up ran; stop_reason is the field that says what Claude wants next.
        #
        #   Good practice: Decide the loop's next move from stop_reason, never from the text, because one reply can hold both text and a tool_use block.
        #   Bad practice: Stopping when the reply has text, or looking for words like "done": the loop ends on "Let me look that up." and the tool call never runs.
        #
        #   So the loop reads response.stop_reason first, and the branches below act on it; the text is kept only for the log and the final answer, inside run_agent(client, messages, call_tool, log).
        # response.stop_reason is Claude's own signal: "tool_use" (run tools), "end_turn" (finished), or another reason.
        reason = response.stop_reason
        # The text blocks are joined only to log them and, on end_turn, to return them; they never decide whether the loop goes on.
        words = "".join(b.text for b in response.content if b.type == "text")
        log(f"[2] round {round_no}: {reason}" + (", with text" if words else ""))

        if reason == "tool_use":
            # Step 3: On "tool_use", continue tool execution: run every tool Claude asked for, each result with its call's id.
            #
            #   tool_use means Claude is waiting for answers, like a colleague who asked you to check two claims. Each call in the reply needs its own result, tagged with that call's id; a call left without one makes the API reject the next request with an error.
            #
            #   Good practice: Run every tool_use block in the reply and answer each with a tool_result carrying its tool_use_id, because Claude may ask for several tools at once.
            #   Bad practice: Running only the first tool call of a reply: the others get no tool_result, and the API refuses the next request.
            #
            #   So every tool_use block runs through call_tool(name, input), and its answer becomes a tool_result with the call's id, its content and is_error, inside run_agent(client, messages, call_tool, log).
            # results collects one tool_result per call, to send back together in Step 4.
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

            # Step 4: Add tool results to conversation context between iterations, all of them in ONE message.
            #
            #   Claude only knows what is in the messages it is sent. Its own reply must be there, unchanged, so the tool_use ids it answers are there too; then come the results. Results split over several messages teach Claude to stop asking for tools together.
            #
            #   Good practice: Append Claude's reply unchanged, then one user message with all its tool_results, so every tool_use is answered in the very next message.
            #   Bad practice: Sending each tool_result in a user message of its own: that history teaches Claude to stop asking for several tools at once, so each round does less.
            #
            #   So messages gets Claude's reply as it was, then one user message with every tool_result, and the next round sends it all: run_agent(client, messages, call_tool, log) goes round again.
            # messages.append({"role": "assistant", ...}) keeps Claude's reply unchanged, with its tool_use blocks and their ids.
            messages.append({"role": "assistant", "content": response.content})
            # One user message with all the results answers every call of that reply.
            messages.append({"role": "user", "content": results})
            log(f"[4]   {len(results)} result(s) sent back")
            # continue goes back to Step 1, which sends the longer conversation.
            continue

        if reason == "end_turn":
            # Step 5: Present the final response only when stop_reason is "end_turn": that is when the loop ends.
            #
            #   end_turn is Claude saying "I'm done". Before it, any text is a note on the way, like "Let me check EX-204"; showing that to the employee as the answer would cut the work short.
            #
            #   Good practice: Treat a reply as the final answer only when stop_reason is end_turn, and keep that reply in the history so the conversation can go on.
            #   Bad practice: Showing the user the first text Claude writes: a note like "Let me check that claim" becomes the answer, and the work stops half done.
            #
            #   So only this branch hands an answer back: it saves the reply, fills in the Run and returns it, the one normal exit of run_agent(client, messages, call_tool, log).
            # The final reply goes into messages too, so a caller can add a new message and run the loop again.
            messages.append({"role": "assistant", "content": response.content})
            # Run(stop_reason, answer, calls) is what the caller gets: here with stop_reason "end_turn" and the text as the answer.
            run.stop_reason, run.answer = reason, words
            log(f"[5] answer: {words}")
            return run

        # Step 6: Handle the other stop reasons correctly too: stop, with no answer and no tool run.
        #
        #   Claude can also stop for other reasons, such as max_tokens (the reply was cut off) or refusal. A payment call cut off half way can look valid and still be wrong, so running it would be dangerous, and showing the half text as the answer would mislead.
        #
        #   Good practice: Handle every other stop_reason, such as max_tokens or refusal, by running no tool and showing no answer; then code decides to retry, raise max_tokens or report.
        #   Bad practice: Treating max_tokens like end_turn or tool_use: the half text of a cut-off reply reaches the user, or a half-written tool call runs.
        #
        #   So the loop records the reason and returns at once, with no answer, and the caller decides what to do next: run_agent(client, messages, call_tool, log) leaves here.
        # run.stop_reason keeps the real reason (max_tokens, refusal ...), so the caller can see why there is no answer.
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
