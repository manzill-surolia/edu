"""
The first call: what each tool_choice promises, and a way round refusals.

  {"type": "auto"}            Claude may call a tool, or answer in text.
                              The default when there are tools.
  {"type": "any"}             Claude must call a tool, and picks which.
  {"type": "tool", "name": "record_event"}
                              Claude must call this one.

These models answer "any" and "tool" with a 400 error:
  Claude Opus 5.6, Opus 5.5, Sonnet 5.6 and Sonnet 5.5,
  and the Fable and Mythos 5.1 and 5.2 models.
Others, such as Opus 5, Sonnet 5 and Haiku 5.5, accept them.
auto works everywhere, so this project sends it.
"""

from __future__ import annotations

from agent.loop import Run, run_agent

TRIES = 2  # the request, and one reminder


def allows(choice: dict, response) -> bool:
    """Could this reply come back when the request had this tool_choice?"""
    called = [block.name for block in response.content if block.type == "tool_use"]
    if choice["type"] == "any":
        return bool(called)
    if choice["type"] == "tool":
        return choice["name"] in called
    return choice["type"] == "auto" or not called  # "none" is the fourth one: no tool may be called


def worked(run: Run, name: str) -> bool:
    return any(call.name == name and not call.result["isError"] for call in run.calls)


def run_first(client, request: str, first: str, *, log, first_choice: dict | None = None, **agent) -> Run:
    # Step 3: Get the first call without forcing it.
    #   Why: some models refuse a forced tool_choice with a 400 error.
    #   - Where allowed: tool_choice {"type": "tool", "name": ...}, then auto.
    #   - Here: send auto, name the tool in the request, check it ran and worked.
    #   - If not, ask again in the same conversation.
    run = run_agent(client, f"{request}\n\nBegin with the tool {first}.", first_choice=first_choice or {"type": "auto"}, **agent)
    for _ in range(TRIES - 1):
        if worked(run, first) or run.stopped_by != "end_turn":  # a cut-off or refused reply would most likely end so again
            break
        log(f"[3] the reply ended without {first}, so code asks again")
        more = run_agent(client, f"{first} has not been called yet. Call it now, then go on with the request.",
                         history=run.messages, **agent)
        more.calls = run.calls + more.calls
        run = more
    return run
