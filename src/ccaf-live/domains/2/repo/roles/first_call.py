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
auto works everywhere, so the team's agents get it.
must_call_a_tool() sends "any" to a model that accepts it.
"""

from __future__ import annotations

from agent.loop import Run, run_agent
from claude_env import MODEL

TRIES = 2  # the request, and one reminder
NO_FORCING = ("claude-opus-5-6", "claude-opus-5-5", "claude-sonnet-5-6", "claude-sonnet-5-5",
              "claude-fable-5-2", "claude-fable-5-1", "claude-mythos-5-2", "claude-mythos-5-1")
# The models that take thinking "disabled"; Haiku 5.5 and Opus 5 at high effort or lower.
THINKING_OFF = ("claude-haiku-5-5", "claude-opus-5", "claude-sonnet-5", "claude-haiku-4-5", "claude-opus-4-8",
                "claude-opus-4-7", "claude-opus-4-6", "claude-opus-4-5", "claude-sonnet-4-6")
FORCING_MODEL = "claude-haiku-5-5"  # takes "any", and thinking "disabled" at its default effort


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


def must_call_a_tool(client, request: str, *, system: str, tools: list[dict], model: str = MODEL):
    """One request that may only be answered with a tool call.

    Returns the model that got it, and the reply; or, when that model
    refuses "any" with a 400 error, the API's reason as text.
    """
    # Step 7: Send tool_choice "any", with thinking off.
    #   Why: with auto, a reply may be text alone; "any" must be a call.
    #   - Claude picks the tool, and writes no text before it.
    #   - Thinking "enabled" (a budget) can't go with "any": turn it off.
    #   - A model that refuses "any" or "disabled" gets Haiku 5.5 instead.
    taken = model.startswith(THINKING_OFF) and not model.startswith(NO_FORCING)  # claude-opus-5-6 starts like claude-opus-5
    model = model if taken else FORCING_MODEL
    try:
        return model, client.messages.create(
            model=model, max_tokens=1024, system=system, tools=tools, tool_choice={"type": "any"},
            thinking={"type": "disabled"}, messages=[{"role": "user", "content": request}])
    except Exception as refused:  # anthropic.BadRequestError; the package is imported only with --live
        if getattr(refused, "status_code", None) != 400:
            raise
        return model, str(refused)
