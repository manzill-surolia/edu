"""2A.10 · Controlling Tool Selection

Problem: Sometimes Claude must call a tool, must not call one, or should make at
most one call at a time, but in the default auto mode it decides for itself. And
forcing a tool doesn't work everywhere: Opus 5.5 rejects forced tool use with an
HTTP 400.

Solution: The four tool_choice modes. auto and none run on Claude Opus 5.5; any
and tool run on Claude Haiku 4.5, because Opus 5.5 rejects forced tool use (on
Opus you get the same result with auto, an instruction, strict and a check). Also
shown: disable_parallel_tool_use, which caps a response at one tool call.

Flow:
  Opus:     auto, Claude decides -> none, text only -> auto, no parallel calls
  Haiku:    any, must call a tool -> tool, must call check_stock
  Opus way: auto + instruction -> check for the call -> retry if missing ↺

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json prints each tool call's input.
import json

# The Anthropic SDK: the client, plus the Message type that responses come back as.
import anthropic
from anthropic.types import Message

# The main model: auto and none run on Opus 5.5.
MODEL = "claude-opus-5-5"
# Forced tool_choice ({"type": "any"} or {"type": "tool", ...}) returns HTTP 400 on
# claude-opus-5-5, so those two modes are shown on Haiku. On Opus, use auto plus an
# instruction (and strict), or structured outputs when you only wanted JSON.
HAIKU = "claude-haiku-4-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment


# Builds one strict tool definition with a single string input.
def tool(name: str, description: str, param: str) -> dict:
    return {
        "name": name, "description": description, "strict": True,
        # The input: one required string parameter and nothing else.
        "input_schema": {
            "type": "object",
            "properties": {param: {"type": "string"}},  # the one input
            "required": [param],
            "additionalProperties": False,  # reject any extra keys
        },
    }


# Two tools, so "any" has a real choice and "tool" can name one of them.
TOOLS = [
    tool("get_order", "Look up an order by id, e.g. A-1001: items and status.",
         "order_id"),  # orders
    tool("check_stock", "Units on hand and restock date for a SKU, e.g. SKU-7.",
         "sku"),  # stock: the tool the forced examples name
]

# PROMPT CACHE: changing tool_choice between requests keeps the cached tools and
# system prompt but invalidates the cached messages. Pick one mode per route and
# keep it, instead of switching it from request to request.


# One request with a given tool_choice mode, on Opus unless another model is passed.
def ask(prompt: str, tool_choice: dict, model: str = MODEL) -> Message:
    # Haiku 4.5 has no adaptive thinking: send it no effort or thinking, and a
    # smaller max_tokens is enough. Opus 5.5 always thinks, so give it room.
    return client.messages.create(
        model=model, max_tokens=16000 if model == MODEL else 1024,
        tools=TOOLS, tool_choice=tool_choice,  # the mode under test
        messages=[{"role": "user", "content": prompt}],
    )


# Prints one table row: the mode, why Claude stopped, and the calls it made (or
# the start of its text when it made none).
def show(label: str, response: Message) -> None:
    calls = [f"{b.name}({json.dumps(b.input)})"
             for b in response.content if b.type == "tool_use"]  # every tool call
    text = "".join(b.text for b in response.content if b.type == "text")
    outcome = ", ".join(calls) if calls else repr(text[:60])  # the calls, or the text
    print(f"{label:38} {response.stop_reason:9} {outcome}")


# Steps 6-8: the Opus substitute for forced tool use.
def require_tool(prompt: str, name: str, attempts: int = 2) -> tuple[Message, bool]:
    """The Opus way to 'force' a tool: auto + an instruction + strict + a check.
    auto does not guarantee a call, so check for it and retry if it is missing."""
    for _ in range(attempts):  # Step 8: retry while the call is missing (↺ step 6)
        # Step 6: auto mode, with an instruction to use the tool added to the prompt.
        response = ask(f"{prompt}\n\nUse the {name} tool to answer.", {"type": "auto"})
        if response.stop_reason in ("max_tokens", "refusal"):
            break  # a cut-off or refused turn: retrying won't help
        # Step 7: check that the named tool was actually called.
        if any(b.type == "tool_use" and b.name == name for b in response.content):
            return response, True
    return response, False  # still no call: the caller must fall back


# One table row per mode, in the order of the flow.
if __name__ == "__main__":
    print(f"{'mode':38} {'stop':9} result")  # table header
    # Step 1: auto. Claude decides whether to call a tool, and which.
    show("auto (Opus)", ask("Where is order A-1001?", {"type": "auto"}))
    # Step 2: none. Claude must answer in text.
    show("none (Opus)", ask("In one sentence, what can you help me with?",
                            {"type": "none"}))  # e.g. a final summary turn
    # Step 3 (PARALLEL CONTROL): at most one tool call in this response.
    show("auto, disable_parallel_tool_use (Opus)",
         ask("Check order A-1001, order A-1002 and stock for SKU-7.",
             {"type": "auto", "disable_parallel_tool_use": True}))
    # Step 4: any. Claude must call some tool, even for a greeting.
    show("any (Haiku)", ask("Hello there!", {"type": "any"}, model=HAIKU))
    # Step 5: tool. Claude must call check_stock, whatever the question.
    show("tool: check_stock (Haiku)",
         ask("Do you sell SKU-7 in blue?", {"type": "tool", "name": "check_stock"},
             model=HAIKU))
    # Steps 6-8 on Opus: auto + instruction + check, retried if the call is missing.
    response, called = require_tool("Do you sell SKU-7 in blue?", "check_stock")
    show("auto + instruction + check (Opus)", response)
    # What the check found: the call, or a sign that a fallback is needed.
    print("  check:", "check_stock was called" if called
          else "no check_stock call after 2 tries: fall back or escalate")
