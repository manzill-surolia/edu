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
    # Step 3: Ensure a specific tool is called first: forced tool selection where allowed, else auto and a check.
    #
    #   Three tool_choice configuration options matter here (a fourth, "none", turns tools off): "auto" lets Claude call a tool or answer in text, "any" makes it call some tool, and forced tool selection, {"type": "tool", "name": "record_event"}, makes it call that one. The researcher has to begin with record_event, but many current models, such as Claude Opus 5.5, answer "any" and a named tool with a 400 error: the API refuses the whole request.
    #
    #   Good practice: To make one tool run first, force it with tool_choice {"type": "tool", "name": ...} where the model accepts it; else ask for it by name and check in code it ran.
    #   Bad practice: Only writing "begin with record_event" in the request and trusting it: with auto, Claude may answer in text or call another tool first, and nothing notices.
    #
    #   So a caller whose model may be forced passes first_choice; otherwise code sends auto, names the tool in the request, checks that it ran, and asks once more, and the rest runs in follow-up turns: run_first(client, request, first, log=log, first_choice=first_choice, **agent).
    # run_agent(..., first_choice=...) sends the choice with the first request only; the follow-up turns go without it, which means auto.
    run = run_agent(client, f"{request}\n\nBegin with the tool {first}.", first_choice=first_choice or {"type": "auto"}, **agent)
    # worked(run, first) looks for a call of that tool that came back without an error; a cut-off or refused reply ends the asking.
    for _ in range(TRIES - 1):
        if worked(run, first) or run.stopped_by != "end_turn":  # a cut-off or refused reply would most likely end so again
            break
        log(f"[3] the reply ended without {first}, so code asks again")
        # One reminder, with history=run.messages, so that Claude goes on in the same conversation.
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
    # Step 7: Set tool_choice "any" to guarantee the model calls a tool rather than returning conversational text.
    #
    #   With auto, Claude may answer with text alone: in the scripted run the researcher's first reply to the claim form is text, not a call of record_event. With "any" the reply has to be a tool_use block: Claude still picks which tool, and it writes no text before it.
    #
    #   Good practice: Use tool_choice "any" when a reply must be a tool call, not text; Claude still picks which tool, and the API doesn't allow it with extended thinking on.
    #   Bad practice: Leaving tool_choice on auto where a step must call a tool: Claude may reply with text alone, as the researcher's first reply to the claim form does here.
    #
    #   The API doesn't take "any" together with extended thinking (thinking "enabled", with a budget of tokens to think in), and a forced reply skips thinking anyway, so thinking is set to "disabled"; a model that refuses "any" or "disabled" is swapped for FORCING_MODEL, Haiku 5.5, and the model that answered is returned, so the run prints it: must_call_a_tool(client, request, system=system, tools=tools, model=model) sends it.
    # taken: the model takes thinking "disabled" and isn't in NO_FORCING, the models that answer "any" with a 400 error.
    taken = model.startswith(THINKING_OFF) and not model.startswith(NO_FORCING)  # claude-opus-5-6 starts like claude-opus-5
    # Any other model is swapped for FORCING_MODEL, which takes both.
    model = model if taken else FORCING_MODEL
    # client.messages.create(...) with tool_choice {"type": "any"} and thinking {"type": "disabled"}; a 400 refusal comes back as text.
    try:
        return model, client.messages.create(
            model=model, max_tokens=1024, system=system, tools=tools, tool_choice={"type": "any"},
            thinking={"type": "disabled"}, messages=[{"role": "user", "content": request}])
    except Exception as refused:  # anthropic.BadRequestError; the package is imported only with --live
        if getattr(refused, "status_code", None) != 400:
            raise
        return model, str(refused)
