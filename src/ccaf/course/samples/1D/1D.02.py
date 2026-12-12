"""1D.02 · Tool Errors, Reasoning Errors, and Environment Errors

Problem: Agent failures come in different kinds. A tool can break or return junk,
Claude can call a tool that doesn't exist or pass bad arguments, and the network,
the API or the file system can let the agent down. One response for all of them
goes wrong: a blind retry repeats Claude's mistake, and giving up on a rate limit
throws away a call that would work a moment later.

Solution: Sort every failure into one of three kinds, each with its own recovery.
Tool errors (the tool broke) get one retry. Reasoning errors (Claude asked for
something wrong) go back as an is_error tool_result with guidance, so Claude
corrects itself. Environment errors (network, rate limits, overload, files) get a
delay and a retry. A step that fails three times escalates to a human instead.

Flow:
  Detect:      check Claude's tool call -> collect events and exceptions
  Classify:    our own event? -> exception or HTTP status? -> tool, reasoning or environment
  Recover:     failures on this step -> escalate at 3, else that kind's recovery
  Tell Claude: is_error tool_result -> guidance for that kind

Run: python 1D.02.py (offline; the SDK error cases run only if anthropic is installed).
"""

# Standard library: json prints the tool_result; Enum names the three error kinds.
import json
from enum import Enum

# The SDK is optional: the demo only borrows its error classes, so skip them if it's missing.
try:  # the SDK is used only for its exception classes; nothing here calls the API
    import anthropic
    import httpx2  # installed with anthropic 1.x; used to build sample SDK errors
except ImportError:
    anthropic = None  # classify() and sample_errors() then skip the SDK cases

# The tools Claude may call, and when to stop retrying and call in a person.
TOOLS = {"get_order", "check_stock", "reserve_stock"}
ESCALATE_AFTER = 3  # failures on one step before a human takes over
Failure = BaseException | dict  # a raised exception, or an event from our checks


# The three kinds of failure. Each one gets its own recovery below.
class ErrorKind(Enum):
    TOOL = "tool"  # the tool raised, or returned output we cannot use
    REASONING = "reasoning"  # Claude picked a wrong tool, wrong args, or a bad answer
    ENVIRONMENT = "environment"  # network, rate limits, overload, files, permissions


# What the agent does next for each kind, unless the step has failed too often.
RECOVERY = {
    ErrorKind.TOOL: "retry once, then is_error tool_result",  # a flaky tool may work
    ErrorKind.REASONING: "is_error tool_result with guidance (no blind retry)",
    ErrorKind.ENVIRONMENT: "wait with backoff, then retry the same call",  # outages pass
}

# PROMPT ADJUSTMENT: the text Claude reads in the is_error result for each kind.
GUIDANCE = {
    ErrorKind.TOOL: "The tool failed twice. Say you could not check this; don't guess.",
    ErrorKind.REASONING: "Correct the call and try again.",  # Claude fixes its own call
    ErrorKind.ENVIRONMENT: "A temporary outage. Tell the customer you will follow up.",
}


# Step 1: check Claude's call before running it. A bad name or bad arguments is a
# reasoning error, caught before any tool runs.
def check_call(name: str, args: dict) -> dict | None:
    """Check Claude's tool call before it runs. Returns a failure event or None."""
    # Claude asked for a tool that doesn't exist.
    if name not in TOOLS:
        return {"event": "unknown_tool",
                "detail": f"there is no tool {name!r}; use one of {sorted(TOOLS)}"}
    # The tool exists, but the arguments make no sense.
    if name == "reserve_stock" and args.get("quantity", 0) < 1:
        return {"event": "invalid_args",
                "detail": f"quantity must be 1 or more, got {args.get('quantity')}"}
    return None  # the call looks fine: let it run


# Steps 3-5: decide which kind a failure is, from what our checks saw or what was raised.
def classify(failure: Failure) -> ErrorKind:
    """Map an exception, or a failure event from our own checks, to an ErrorKind."""
    # Step 3: an event from our own checks arrives as a dict, not an exception.
    if isinstance(failure, dict):
        # Junk from a tool is a tool error; a bad call or a bad answer is reasoning.
        if failure["event"] == "bad_tool_output":
            return ErrorKind.TOOL
        return ErrorKind.REASONING
    # Step 4: the exception type, or the HTTP status of an API error.
    # Timeouts, dropped connections, missing files and permissions are environment.
    if isinstance(failure, (TimeoutError, ConnectionError,
                            FileNotFoundError, PermissionError)):
        return ErrorKind.ENVIRONMENT
    # SDK errors can only be checked when the SDK is installed.
    if anthropic is not None:
        # 429, network drops, timeouts (APITimeoutError is an APIConnectionError),
        # and 500, 502, 503, 504 or 529 overloaded.
        if isinstance(failure, (anthropic.RateLimitError,
                                anthropic.APIConnectionError)):
            return ErrorKind.ENVIRONMENT  # rate limited, or no connection
        if isinstance(failure, anthropic.APIStatusError) and failure.status_code >= 500:
            return ErrorKind.ENVIRONMENT  # a server-side error: it may pass
    # Step 5: each branch returns one of the three kinds; this is the last one.
    return ErrorKind.TOOL  # anything else a tool raised


# Steps 6-7: `failures` is how often this step has failed so far (step 6); it decides
# between escalating and the kind's own recovery (step 7).
def next_action(kind: ErrorKind, failures: int) -> str:
    if failures >= ESCALATE_AFTER:  # ESCALATE: the same step keeps failing
        return "escalate to a human, with the error history"
    return RECOVERY[kind]  # otherwise, the recovery for this kind


# Steps 8-9: what Claude reads back. is_error says the call failed; the guidance says
# what to do next instead of guessing.
def to_tool_result(tool_use_id: str, error: Failure) -> dict:
    """The is_error block that tells Claude what went wrong and what to do next."""
    kind = classify(error)
    is_event = isinstance(error, dict)
    # Our events carry a detail; for an exception, show its type and message.
    detail = error["detail"] if is_event else f"{type(error).__name__}: {error}"
    # Step 8: an is_error tool_result, tied to Claude's call by tool_use_id.
    return {
        "type": "tool_result",
        "tool_use_id": tool_use_id,  # which call this answers
        # Step 9: the kind, what happened, and the guidance for that kind.
        "content": f"{kind.value} error: {detail}. {GUIDANCE[kind]}",
        "is_error": True,  # Claude sees that the call failed
    }


# Step 2: a spread of failures an agent might meet, from our checks and from raised errors.
def sample_errors() -> list[tuple[str, Failure, int]]:
    """(what happened, the failure, failures so far on that step)."""
    # Events our own checks would record: junk tool output, and an answer that failed a check.
    bad_output = {"event": "bad_tool_output", "detail": "get_order returned HTML"}
    bad_answer = {"event": "failed_validation", "detail": "wrong restock date"}
    # The expected kind is noted on each line.
    cases = [
        ("check_stock raised", ValueError("stock feed row 14 is malformed"), 1),  # tool
        ("get_order returned HTML", bad_output, 1),  # tool
        ("called refund_all", check_call("refund_all", {}), 1),  # reasoning
        ("reserved -2 units", check_call("reserve_stock", {"quantity": -2}), 1),  # reasoning
        ("answer failed validation", bad_answer, 1),  # reasoning
        ("stock API timed out", TimeoutError("no reply in 10s"), 1),  # environment
        ("returns.csv missing", FileNotFoundError("returns.csv"), 1),  # environment
        ("ledger is read-only", PermissionError("ledger.db"), 1),  # environment
        ("check_stock raised, 3rd time", ValueError("row 14 is malformed"), 3),  # escalate
    ]
    # SDK errors, built the way a real HTTP response would raise them.
    if anthropic is not None:
        # A fake request for the SDK errors to point at.
        request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
        sdk_cases = {429: anthropic.RateLimitError, 529: anthropic.APIStatusError}
        for status, cls in sdk_cases.items():  # rate limited, overloaded
            # A response with this status, wrapped in the error the SDK would raise.
            response = httpx2.Response(status, request=request)
            error = cls(f"HTTP {status}", response=response, body=None)
            cases.append((f"Claude API {status}", error, 1))
        # No response at all: the network is down.
        offline = anthropic.APIConnectionError(request=request)
        cases.append(("Claude API unreachable", offline, 1))
    return cases  # every failure the demo classifies


# Classify every sample failure and print its recovery, then show one is_error result.
if __name__ == "__main__":
    for label, failure, failures in sample_errors():
        kind = classify(failure)  # steps 3-5
        print(f"{label:<30}{kind.value:<13}-> {next_action(kind, failures)}")  # steps 6-7
    if anthropic is None:
        print("(anthropic is not installed: skipped the SDK error cases)")
    # Steps 1 and 8-9: a bad call caught by our check, turned into what Claude reads back.
    bad_call = check_call("reserve_stock", {"sku": "SKU-7", "quantity": -2})
    print("\nWhat Claude gets back for the bad reserve_stock call:")
    print(json.dumps(to_tool_result("toolu_01", bad_call), indent=2))
