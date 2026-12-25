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


#   Good practice: To make one tool run first, force it with tool_choice {"type": "tool", "name": ...} where the model accepts it; else ask for it by name and check in code it ran.

#   Bad practice: Only writing "begin with record_event" in the request and trusting it: with auto, the model may answer in text or call another tool first, and nothing notices.

# run_first(): runs an agent that must begin with one tool, and asks once more if that tool didn't work.
#   def run_first(...)         makes a function with this name
#   client                     the connection to the model
#   request: str               input: what is asked, as text
#   first: str                 input: the tool to call first, "record_event"
#   *                          the inputs after it are given by name
#   log                        input: the function that gets each log line
#   first_choice: dict | None  input: a tool_choice for the first
#                              request, or None
#   = None                     when it is left out: "auto" is sent
#   **agent                    the other named inputs, as a dict: system,
#                              tools and call_tool
#   -> Run                     returns a Run: what happened in the run
def run_first(client, request: str, first: str, *, log, first_choice: dict | None = None, **agent) -> Run:
    # Step 3:

    # We run the request with run_agent(), with a last line that names the tool to begin with.
    #   run_agent(client, ...)     the loop: the model asks for tools until
    #                              it is done
    #   f"{request}\n\nBegin ..."  the request, an empty line, then
    #                              "Begin with the tool record_event."
    #   first_choice or {...}      the tool_choice of the first request;
    #                              {"type": "auto"} when none was given
    #   **agent                    its keys, each as a named input:
    #                              system=..., tools=..., call_tool=...
    run = run_agent(client, f"{request}\n\nBegin with the tool {first}.", first_choice=first_choice or {"type": "auto"}, **agent)

    # TRIES is 2, the request and one reminder, so the loop runs TRIES - 1 times: at most one reminder.
    #   range(TRIES - 1)  the numbers to count through: here only 0
    #   for _ in ...      runs the lines below once for each number;
    #                     "_" is a name for a value that nobody reads
    for _ in range(TRIES - 1):
        # We stop asking when the tool has run, or when the run didn't end in the normal way: it would most likely end so again.
        #   worked(run, first)            True when that tool was called and
        #                                 came back without an error
        #   run.stopped_by != "end_turn"  True when the run ended another
        #                                 way: cut off, or refused
        #   break                         leaves the for loop
        if worked(run, first) or run.stopped_by != "end_turn":
            break

        # We log that the reply ended without the tool, so code asks again.
        log(f"[3] the reply ended without {first}, so code asks again")

        # One reminder with run_agent(), as the next message of the same conversation.
        #   f"{first} has not ..."  the reminder: "record_event has not
        #                           been called yet. Call it now, ..."
        #   history=run.messages    the messages so far go along, so the
        #                           model goes on where it stopped
        #   **agent                 the same system, tools and call_tool
        #   more = ...              the Run of this second part
        more = run_agent(client, f"{first} has not been called yet. Call it now, then go on with the request.",
                         history=run.messages, **agent)

        # We put the calls of the first run before the new ones, so the Run holds all of them.
        more.calls = run.calls + more.calls

        # The longer Run becomes the one we keep.
        run = more

    # We return the Run.
    return run


#   Good practice: Use tool_choice "any" when a reply must be a tool call, not text; the model still picks which tool, and the API doesn't allow it with extended thinking on.

#   Bad practice: Leaving tool_choice on auto where a step must call a tool: the model may reply with text alone, as the researcher's first reply to the claim form does here.

# must_call_a_tool(): sends one request that may only be answered with a tool call.
#   def must_call_a_tool(...)  makes a function with this name
#   client                     the connection to the model
#   request: str               input: what is asked, as text
#   *                          the inputs after it are given by name
#   system: str                input: the system prompt
#   tools: list[dict]          input: the tools the model may call
#   model: str                 input: the name of the model to ask
#   = MODEL                    when it is left out: the project's model
#   -> tuple                   returns two values: the model that was asked,
#                              then its reply, or the text of a 400 refusal
def must_call_a_tool(client, request: str, *, system: str, tools: list[dict], model: str = MODEL) -> tuple:
    # Step 7:

    # taken becomes True when this model accepts tool_choice "any" with thinking "disabled", and False when not.
    #   model.startswith(THINKING_OFF)  True when the name begins like one
    #                                   in that tuple: "claude-opus-5"
    #   and not ...(NO_FORCING)         and like none that refuse "any":
    #                                   "claude-opus-5-6" begins like
    #                                   "claude-opus-5" too, so we need both
    taken = model.startswith(THINKING_OFF) and not model.startswith(NO_FORCING)

    # Any other model is swapped for FORCING_MODEL, which takes both tool_choice "any" and thinking "disabled".
    #   model if taken      the model stays when taken is True
    #   else FORCING_MODEL  otherwise "claude-haiku-5-5" is asked
    model = model if taken else FORCING_MODEL

    # We send the request and return the model with the reply; a 400 refusal is caught below.
    try:
        # We send the request with client.messages.create(), and return the model's name with the reply.
        #   return model, ...              gives back two values at once
        #   client.messages.create(...)    sends it and waits for the reply
        #   model=model                    which model answers
        #   max_tokens=1024                the reply's limit, in tokens
        #   system=system, tools=tools     the system prompt and the tools
        #   tool_choice={"type": "any"}    the reply must be a tool call;
        #                                  the model picks which tool
        #   thinking={"type": "disabled"}  no thinking before the reply:
        #                                  "any" is refused with it on
        #   messages=[{...}]               one user message: the request
        return model, client.messages.create(
            model=model, max_tokens=1024, system=system, tools=tools, tool_choice={"type": "any"},
            thinking={"type": "disabled"}, messages=[{"role": "user", "content": request}])

    # An error from the request lands here, and we look at what kind it is.
    #   except Exception  catches every kind of error: the package with
    #                     anthropic.BadRequestError is imported only
    #                     with --live
    #   as refused        the name that the error gets in the lines below
    except Exception as refused:
        # Anything but a 400 error is raised again.
        #   getattr(refused, "status_code", None)  the error's status_code,
        #                                          or None without one
        #   != 400                                 true for any other error
        #   raise                                  passes the error on
        if getattr(refused, "status_code", None) != 400:
            raise

        # A 400 refusal comes back as text, with the model it was sent to.
        return model, str(refused)
