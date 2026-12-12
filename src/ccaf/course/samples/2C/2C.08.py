"""2C.08 · Choosing Built-in vs Custom — Boundaries and Tradeoffs

Problem: Some tasks read private data or change your systems, some must pass
your own audit, and some need only the public web or a sandbox. Pick the wrong
kind of tool and either work that must stay inside your systems runs outside
them, or you write and host code that Anthropic already runs. A request that
needs both kinds must also handle two kinds of tool calls in one loop.

Solution: A few rules choose between a built-in tool (Anthropic runs it) and a
custom tool (your code runs it); the first rule that matches wins. Then one
request mixes both. Web search runs on Anthropic's servers and its results
arrive inside the response. get_order runs in your code, behind your auth and
audit, so the loop answers only that call.

Flow:
  Rules:     data or side effects? -> needs your audit? -> public web? -> built-in or custom
  Each turn: call Claude with both tools -> log the search -> run get_order -> send its result ↺

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json formats the order; dataclass describes each need.
import json
from dataclasses import dataclass

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()


# One task to place on either side of the boundary, described by four yes/no questions.
@dataclass
class Need:
    task: str
    private_data: bool = False  # does it read data only your systems hold?
    side_effects: bool = False  # does it change something in your systems?
    your_audit: bool = False  # must it run under your auth, logging and audit?
    public_web: bool = False  # is the answer on the public web?


# The decision rules, checked in order (steps 1-4).
def choose(need: Need) -> tuple[str, str]:
    """Returns (built-in or custom, reason). The first rule that matches wins."""
    # Step 1: anything that touches your data or systems needs your own code.
    if need.private_data or need.side_effects:
        return "custom", "only your code can reach your data and systems"
    if need.your_audit:  # Step 2: public data, but every call must be logged by you
        return "custom", "it must pass through your own auth and audit trail"
    if need.public_web:  # Step 3: public pages, no special checks
        return "built-in", "web_search / web_fetch: hosted, nothing to run"
    # Step 4: what is left is pure computation, which the hosted sandbox can do.
    return "built-in", "code_execution: a hosted sandbox, nothing to manage"


# TRADEOFFS. Built-in: no code to write or host, and results come back in the same
# response; but it runs off your network, within Anthropic's limits (max_uses,
# allowed_domains), billed per use, with no room for your own checks. Custom: you
# control data access, auth, logging and latency; you also own the code, the
# hosting and the loop that runs it.
NEEDS = [
    Need("look up order A-1001", private_data=True),  # custom
    Need("refund order A-1002", private_data=True, side_effects=True),  # custom
    Need("find a carrier's holiday cutoff dates", public_web=True),  # built-in
    Need("check rival prices (compliance logs every fetch)",
         public_web=True, your_audit=True),  # custom: the audit rule comes first
    Need("work out mean and spread of daily orders"),  # built-in: code_execution
]

# The private data only your code can reach, and the two tools for the mixed request.
ORDERS = {"A-1001": {"sku": "SKU-7", "qty": 2, "status": "backordered",
                     "carrier": "UPS", "ship_by": "2026-12-15"}}
TOOLS = [
    # BUILT-IN: Anthropic runs it; you get server_tool_use + web_search_tool_result.
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 2,
     "allowed_domains": ["ups.com", "usps.com", "fedex.com"]},  # carriers' sites only
    # CUSTOM: Claude returns tool_use; your code runs it and returns tool_result.
    {
        "name": "get_order",  # what Claude calls the tool
        "description": "Look up an order in the shop database by id, e.g. A-1001. "
        "Returns SKU, quantity, status, carrier and ship-by date. Use it for any "
        "question about a specific order.",  # what Claude reads to decide when to use it
        "strict": True,  # Claude's input must match the schema exactly
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},  # one string field
            "required": ["order_id"],
            "additionalProperties": False,  # reject any extra keys
        },
    },
]


# Runs a custom tool call in your own code: the only calls the loop must answer.
def run_custom(name: str, args: dict) -> tuple[str, bool]:
    """Your side of the boundary: your data, your checks. Returns (output, failed)."""
    # Step 7: your code runs the call; this is where auth and audit would go.
    if name == "get_order" and args.get("order_id") in ORDERS:
        return json.dumps(ORDERS[args["order_id"]]), False
    return f"No result for {name}({args})", True  # failed: Claude sees an error result


# The agent loop for a mixed request: built-in calls arrive answered, custom ones don't.
def answer(question: str, max_turns: int = 8) -> str:
    messages = [{"role": "user", "content": question}]
    for _ in range(max_turns):  # bounded, so it can't loop forever
        # Step 5: call Claude with one built-in and one custom tool.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        # Step 6: log the built-in calls. They already ran on Anthropic's servers.
        for block in response.content:  # built-in calls: already run and answered
            if block.type == "server_tool_use":
                print(f"  [Anthropic's servers] {block.name}({block.input})")
            elif block.type == "web_search_tool_result":
                found = block.content  # a list of results, or an error block
                if isinstance(found, list):  # results arrive with the call: nothing to run
                    print(f"  [Anthropic's servers] {len(found)} search results")
                else:
                    print(f"  [Anthropic's servers] search error: {found.error_code}")
        # How the turn ended decides what happens next.
        if response.stop_reason == "pause_turn":
            continue  # the server paused its tool loop; send the turn back to resume
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        if response.stop_reason != "tool_use":  # no custom call left: the answer
            return "".join(b.text for b in response.content if b.type == "text")

        # Step 7: run each custom call in your own code.
        results = []
        for block in response.content:  # custom calls: only these need an answer
            if block.type != "tool_use":
                continue  # text and built-in blocks need no reply
            output, failed = run_custom(block.name, block.input)
            print(f"  [your code]           {block.name}({block.input}) -> {output}")
            # tool_use_id ties the result to Claude's call; is_error flags a failure.
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": output, "is_error": failed})
        messages.append({"role": "user", "content": results})  # Step 8: ↺ step 5
    raise RuntimeError(f"no answer after {max_turns} turns")


# Classify the five needs, then run one request that uses both kinds of tool.
if __name__ == "__main__":
    for need in NEEDS:  # Steps 1-4 for each need
        kind, why = choose(need)
        print(f"{need.task:<50} {kind:<9} {why}")
    print()
    # Needs the private order (custom) and the carrier's public site (built-in).
    print(answer("Order A-1001 ships with its carrier on its ship-by date. Will it "
                 "arrive before December 25 by ground? Check the carrier's site."))
