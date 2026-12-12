"""1A.04 · Loop Control — Stopping, Iterating, and Escalating

Problem: A loop that only ends when Claude stops asking for tools can run
forever, burn through tokens or keep retrying a broken tool, and the caller
never learns why it stopped.

Solution: An agent loop needs explicit exits, and it should say which one it
took. This loop stops when the task is complete, the turn or token budget runs
out, too many tool calls fail in a row, or a stop signal arrives: Claude
escalates to a human, refuses, or hits max_tokens.

Flow:
  Each turn:   call Claude -> stop signal? -> run the tools -> still in budget? ↺
  Stop signal: refusal, max_tokens or escalation -> return that reason
  Complete:    answer with no tool_use -> return "complete"
  Limit hit:   3 errors in a row, tokens or turns -> return that reason

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json formats tool results; dataclass gives a tidy result type.
import json
from dataclasses import dataclass

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The loop's limits. Each one is an explicit exit, so the loop can't run forever.
MAX_TURNS = 8               # turn budget
MAX_TOKENS_TOTAL = 60_000   # token budget for the whole run (billed tokens)
MAX_CONSECUTIVE_ERRORS = 3  # error threshold

# One order, lost in transit. Compensation is beyond the tools, so Claude must escalate.
ORDERS = {"A-1001": {"status": "lost in transit", "value_usd": 240}}


# Builds a strict JSON schema from name=type pairs, e.g. schema(order_id="string").
def schema(**props: str) -> dict:
    return {
        "type": "object",
        "properties": {name: {"type": kind} for name, kind in props.items()},  # one per input
        "required": list(props),        # every input is required
        "additionalProperties": False,  # and nothing else is allowed
    }


# The tools Claude may call. escalate_to_human is special: calling it is how
# Claude asks the loop to stop and hand the case to a person.
TOOLS = [
    # A normal lookup tool.
    {
        "name": "get_order",  # look up one order
        "description": "Look up an order by id, e.g. A-1001.",
        "strict": True,
        "input_schema": schema(order_id="string"),  # one string: the order id
    },
    # The escape hatch. Its description tells Claude when to use it.
    {
        "name": "escalate_to_human",  # ends the loop with reason "escalated"
        "description": "Hand the case to a human agent. Use this when the customer "
        "needs something your tools can't do, such as compensation for a lost order.",
        "strict": True,  # Claude's input must match the schema exactly
        "input_schema": schema(reason="string"),  # Claude says why it's escalating
    },
]


# What the caller gets back: which exit fired, what was said, and the cost so far.
@dataclass
class LoopResult:
    reason: str  # complete, escalated, refusal, max_tokens, error_threshold,
    #              token_budget or turn_budget
    detail: str  # Claude's last words, or the escalation reason
    turns: int   # how many turns the run took
    tokens: int  # billed tokens used across all turns


# Runs one tool call. Returns (content, failed); failures feed the error count.
def run_tool(name: str, args: dict) -> tuple[str, bool]:
    # The only lookup that succeeds: get_order with a known order id.
    if name == "get_order" and args["order_id"] in ORDERS:
        return json.dumps(ORDERS[args["order_id"]]), False
    # Anything else is a failed call, which Claude sees as an error result.
    return f"No result for {name}({args})", True


# The agent loop, with every way out made explicit and reported to the caller.
def agent(goal: str) -> LoopResult:
    # The history starts with the goal; tokens and errors are running totals for the limits.
    messages = [{"role": "user", "content": goal}]
    tokens = errors = 0
    # The turn budget: at most MAX_TURNS passes through the loop.
    for turn in range(1, MAX_TURNS + 1):
        # Step 1: call Claude with the whole history.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, tools=TOOLS, messages=messages
        )
        # Every turn re-sends the history, so input tokens grow each turn.
        tokens += response.usage.input_tokens + response.usage.output_tokens
        # Keep Claude's turn in the history, and its text in case this turn is the last.
        messages.append({"role": "assistant", "content": response.content})
        said = "".join(b.text for b in response.content if b.type == "text")

        # Steps 2, 5-6 (STOP SIGNAL from the API): the turn can't be trusted to
        # continue, so return that reason.
        if response.stop_reason in ("refusal", "max_tokens"):
            return LoopResult(response.stop_reason, said, turn, tokens)
        # Steps 7-8 (TASK COMPLETE): Claude answered without asking for a tool.
        if response.stop_reason != "tool_use":
            return LoopResult("complete", said, turn, tokens)

        # Step 3: run the tools.
        results = []
        for block in (b for b in response.content if b.type == "tool_use"):
            # Steps 5-6 (STOP SIGNAL from the model): it chose to escalate. A real
            # system would hand over the state here (see 1D.09).
            if block.name == "escalate_to_human":
                return LoopResult("escalated", block.input["reason"], turn, tokens)
            # A normal tool: run it, and count the failures that happen in a row.
            content, failed = run_tool(block.name, block.input)
            errors = errors + 1 if failed else 0  # count failures in a row
            # Package the result for Claude; tool_use_id ties it to its call.
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": content, "is_error": failed})

        # Step 4: still in budget? If not, steps 9-10 return the limit that was hit.
        if errors >= MAX_CONSECUTIVE_ERRORS:  # ERROR THRESHOLD
            return LoopResult("error_threshold", content, turn, tokens)
        if tokens >= MAX_TOKENS_TOTAL:        # TOKEN BUDGET
            return LoopResult("token_budget", said, turn, tokens)
        messages.append({"role": "user", "content": results})  # ↺ step 1

    # The loop ran out of turns before any other exit fired.
    return LoopResult("turn_budget", "gave up", MAX_TURNS, tokens)  # TURN BUDGET (step 10)


# Two goals: the first completes; the second needs a human, so Claude escalates.
if __name__ == "__main__":
    for goal in (
        "What is the status of order A-1001?",               # expected exit: complete
        "Order A-1001 never arrived. I want compensation.",  # expected exit: escalated
    ):
        # Run the loop, then report which exit it took and what it cost.
        r = agent(goal)
        print(f"{goal}\n  -> {r.reason} after {r.turns} turns, {r.tokens} tokens")
        print(f"     {r.detail}\n")
