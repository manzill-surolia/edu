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


# run_agent(): the agentic loop; it runs each tool the model asks for and goes round again while stop_reason is "tool_use".
#   def run_agent(...)    makes a function with this name; main() here and
#                         handle() in agent/concerns.py run it
#   client                the connection to the model, or scripted replies
#   messages: list[dict]  input: the history so far, [{"role": "user",
#                         "content": "Please pay back my claims EX-204
#                         and EX-220."}]; it grows as the loop runs
#   call_tool             input: runs one tool, call_tool(name, input),
#                         and returns {"content": [...], "isError": bool}
#                         like an MCP server; agent_tools() makes it
#   log=quiet             where the log goes; quiet writes it nowhere
#   -> Run                returns a Run: stop_reason, answer and calls
def run_agent(client, messages: list[dict], call_tool, log=quiet) -> Run:
    # We make an empty Run for this run's record; `messages` grows as the loop runs, so the caller can add a message and continue.
    run = Run()

    #   Good practice: Send the full message history, the system prompt and the tools on every Messages API call, because the API keeps no memory between requests.

    #   Bad practice: Sending only the newest message or tool result: the model loses the first question and the earlier results, and answers something else or asks again.

    # Step 1:

    # We log the employee's message, the last one in messages.
    log(f"[1] employee: {messages[-1]['content']}")

    # We go round at most MAX_ROUNDS (12) times; that is only a safety net, and stop_reason, read in Step 2, is what ends a normal run.
    for round_no in range(1, MAX_ROUNDS + 1):
        # We send the whole conversation again with client.messages.create(), because the API keeps no memory between requests.
        #   model=MODEL         which model answers
        #   max_tokens=16000    the reply's upper limit, in tokens
        #   system=SYSTEM       the system prompt of agent/prompts.py
        #   tools=CLAUDE_TOOLS  the tools the model may ask for
        #   messages=messages   the whole history, in every round
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM,
                                          tools=CLAUDE_TOOLS, messages=messages)

        #   Good practice: Decide the loop's next move from stop_reason, never from the text, because one reply can hold both text and a tool_use block.

        #   Bad practice: Stopping when the reply has text, or looking for words like "done": the loop ends on "Let me look that up." and the tool call never runs.

        # Step 2:

        # We read the reply's stop_reason, which decides what happens next.
        reason = response.stop_reason

        # We start an empty list for the text of the reply's text blocks.
        text_parts = []

        # We go through the blocks of the reply (response.content) one at a time, in their order.
        for block in response.content:
            # If the block is text (its type is "text"), we add its text to text_parts; a tool_use block is left out.
            if block.type == "text":
                text_parts.append(block.text)

        # We join the texts into one (words), only to log it and, on end_turn, to return it; the text never decides whether the loop goes on.
        words = "".join(text_parts)

        # If the reply has text (words is not ""), we set text_note to ", with text" for the log.
        if words:
            text_note = ", with text"
        else:
            # If not, we set text_note to "", so the log adds nothing after the stop_reason.
            text_note = ""

        # We log the round number, the stop_reason and the note: "[2] round 1: tool_use, with text".
        log(f"[2] round {round_no}: {reason}" + text_note)

        # If the model asks for tools (stop_reason "tool_use"), we run them and send the results back.
        if reason == "tool_use":
            #   Good practice: Run every tool_use block in the reply and answer each with a tool_result carrying its tool_use_id, because the model may ask for several tools at once.

            #   Bad practice: Running only the first tool call of a reply: the others get no tool_result, and the API refuses the next request.

            # Step 3:

            # We start an empty list for the tool_result blocks.
            results = []

            # We start an empty list for the tool calls of the reply.
            tool_calls = []

            # We go through the blocks of the reply (response.content) one at a time, in their order.
            for block in response.content:
                # If the block asks for a tool (its type is "tool_use"), we add it to tool_calls; a text block is left out.
                if block.type == "tool_use":
                    tool_calls.append(block)

            # We go through every tool call of the reply, in the order the model asked for them.
            for block in tool_calls:
                # call_tool(block.name, block.input) runs the tool and returns MCP's {"content": [...], "isError": bool}.
                result = call_tool(block.name, block.input)

                # The tool_result carries block.id, so the model knows which call each answer belongs to; is_error tells it the call failed.
                #   results.append({...})          adds a dict at the end
                #   "type": "tool_result"          says what the dict is
                #   "tool_use_id": block.id        the call that it answers
                #   "content": result["content"]   what the tool gave back
                #   "is_error": result["isError"]  True when the tool failed
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})

                # run.calls records the call: the record a check reads instead of the answer's wording.
                #   "name": block.name             the tool: "get_expense"
                #   "input": block.input           its input: {"expense_id":
                #                                  "EX-204"}
                #   "output": read_result(result)  the JSON object inside
                #                                  the result, as a dict
                #   "failed": result["isError"]    True when the call failed
                run.calls.append({"name": block.name, "input": block.input,
                                  "output": read_result(result), "failed": result["isError"]})

                # We put the input's values into one text, joined by spaces, for the log.
                #   block.input.values()  the input's values, without names
                #   str(v) for v in ...   turns each value into text: "84.5"
                #   " ".join(...)         one text of them: "EX-204 84.5"
                given = " ".join(str(v) for v in block.input.values())

                # We log the tool's name and its input values: "[3]   get_expense EX-204".
                log(f"[3]   {block.name} {given}")

            #   Good practice: Append the model's reply unchanged, then one user message with all its tool_results, so every tool_use is answered in the very next message.

            #   Bad practice: Sending each tool_result in a user message of its own: that history teaches the model to stop asking for several tools at once, so each round does less.

            # Step 4:

            # We append the model's reply unchanged, as the assistant's message.
            messages.append({"role": "assistant", "content": response.content})

            # One user message with all the results answers every call of that reply.
            messages.append({"role": "user", "content": results})

            # We log how many results were sent back.
            log(f"[4]   {len(results)} result(s) sent back")

            # continue goes back to Step 1, which sends the longer conversation.
            continue

        # If the model has finished (stop_reason "end_turn"), we keep its reply and return the answer.
        if reason == "end_turn":
            #   Good practice: Treat a reply as the final answer only when stop_reason is end_turn, and keep that reply in the history so the conversation can go on.

            #   Bad practice: Showing the user the first text the model writes: a note like "Let me check that claim" becomes the answer, and the work stops half done.

            # Step 5:

            # We append the final reply to messages too, so the conversation can go on.
            messages.append({"role": "assistant", "content": response.content})

            # We set run.stop_reason to "end_turn"; this Run is what the caller gets.
            run.stop_reason = reason

            # We set run.answer to the reply's text (words).
            run.answer = words

            # We log the answer.
            log(f"[5] answer: {words}")

            # We return the Run to the caller.
            return run

        #   Good practice: Handle every other stop_reason, such as max_tokens or refusal, by running no tool and showing no answer; then code decides to retry, raise max_tokens or report.

        #   Bad practice: Treating max_tokens like end_turn or tool_use: the half text of a cut-off reply reaches the user, or a half-written tool call runs.

        # Step 6:

        # Any other stop_reason, such as max_tokens, goes into the Run as it is.
        run.stop_reason = reason

        # We log that the run is unfinished: no tool run, no answer.
        log(f"[6] unfinished ({reason}): no tool run, no answer")

        # We return now: no tool of this reply runs, and run.answer stays empty.
        return run

    # If all MAX_ROUNDS rounds pass, we return the Run with its starting stop_reason, "round_limit".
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
