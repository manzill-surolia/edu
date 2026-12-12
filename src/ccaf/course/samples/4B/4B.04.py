"""4B.04 · Extended Thinking — When and How to Use It

Problem: On Opus 5.5 thinking is always on and effort is the only dial, but more
effort costs output tokens and time. Without measuring, it is easy to pay for high
effort on an easy lookup or to give a hard stock allocation too little, and a tool
loop that drops or edits the signed thinking blocks loses its reasoning or gets a 400.

Solution: Run an effort sweep (low, medium, high) on an easy lookup and a hard stock
allocation. It prints the output tokens and the wall time of each run, so the cost of
more thinking shows up next to the task that needs it. Also: a rule of thumb for
picking effort, and a tool loop that hands the thinking blocks back unchanged.

Flow:
  Sweep:     easy and hard task -> low, medium, high effort -> print tokens and seconds
  Pick:      kind of task -> rule-of-thumb effort
  Tool loop: call at plan effort -> append the full content -> run check_stock -> send the results ↺

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json formats tool results; time measures each run.
import json
import time

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()
# HEADROOM: thinking counts toward max_tokens even when its text is not returned.
# 16000 leaves room for high-effort thinking plus the answer. If a run stops with
# "max_tokens", raise the limit rather than cutting the effort.
MAX_TOKENS = 16000

# CONTROL: on Opus 5.5 thinking is always on and effort is the only dial. Both
# thinking={"type": "disabled"} and {"type": "enabled", "budget_tokens": N} return
# HTTP 400. Send thinking={"type": "adaptive", "display": "summarized"} only when you
# want to read it; the default display ("omitted") returns empty thinking blocks.

# Step 1: two tasks. EASY: the answer is in the prompt.
EASY = ("Order A-1001 shipped on 2026-09-28 with DHL, tracking number 00340434. "
        "Which carrier shipped A-1001? Answer in a few words.")
# HARD: four backorders and rules that interact (priority order, complete-only orders).
BACKORDERS = """Backorders for SKU-7:
A-1001: 3 units, placed 2026-09-01, standard customer, ships complete only
A-1002: 2 units, placed 2026-09-03, business account, ships complete only
A-1003: 4 units, placed 2026-09-02, standard customer, accepts partial shipments
A-1004: 1 unit, placed 2026-09-05, replacement for a faulty unit
Rules, in priority order: replacements first; then business accounts; then the oldest
order first. An order that ships complete only gets all of its units or none.
Give the units per order and the units left over."""
HARD = "We have 7 units of SKU-7 on hand.\n" + BACKORDERS  # the stock is in the prompt
TOOL_TASK = "Check the stock of SKU-7, then allocate it.\n" + BACKORDERS  # needs a tool


# One run at one effort: returns output tokens, seconds and the stop reason.
def run(prompt: str, effort: str) -> tuple[int, float, str]:
    start = time.perf_counter()  # wall time includes all the thinking
    # Step 2: the same prompt at the given effort; nothing else changes.
    response = client.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, output_config={"effort": effort},  # the dial
        messages=[{"role": "user", "content": prompt}],
    )
    seconds = time.perf_counter() - start  # stop the clock
    # COST: thinking is billed as output tokens (all of it, not the summary you can
    # read), so usage.output_tokens is where more effort shows up on the bill.
    return response.usage.output_tokens, seconds, response.stop_reason


# Step 5: map a kind of task (step 4) to an effort level.
def pick_effort(task_kind: str) -> str:
    """Rule of thumb for a route's effort. Measure on your own cases, then pin it:
    changing effort between requests invalidates the prompt cache."""
    return {
        "lookup": "low",    # the answer is in the prompt; thinking adds little
        "classify": "low",  # tagging, routing, judges: cheap and frequent
        "write": "medium",  # the Opus 5.5 default: drafts, summaries, analysis
        "plan": "high",     # constraints that interact: allocation, scheduling
        "agent": "high",    # long tool loops; xhigh or max only for a measured gain
    }.get(task_kind, "medium")  # unknown kinds get the default


# The stock the tool reports, and the one tool Claude can call to read it.
STOCK = {"SKU-7": {"on_hand": 7, "next_delivery": "2026-10-14"}}
TOOLS = [{
    "name": "check_stock",  # the name Claude calls it by
    "description": "Units on hand and the next delivery date for a SKU, e.g. SKU-7. "
                   "Use it before allocating stock.",  # tells Claude when to call it
    "strict": True,  # the input must match the schema exactly
    "input_schema": {"type": "object", "properties": {"sku": {"type": "string"}},
                     "required": ["sku"], "additionalProperties": False},  # one SKU
}]


# A tool loop at "plan" effort that keeps the thinking blocks intact between rounds.
def allocate_with_tool(prompt: str, max_rounds: int = 5) -> str:
    messages = [{"role": "user", "content": prompt}]
    for _ in range(max_rounds):  # ↺ steps 6-9, bounded by max_rounds
        # Step 6: call Claude at the effort the rule of thumb picks for planning.
        response = client.messages.create(
            model=MODEL, max_tokens=MAX_TOKENS, tools=TOOLS,  # the tool, every round
            output_config={"effort": pick_effort("plan")}, messages=messages,
        )
        # Step 7: THINKING IN TOOL LOOPS: append the full content. The thinking blocks
        # go back unmodified (they are signed); dropping or editing them loses the
        # reasoning carried between tool calls and can be rejected with a 400.
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason in ("max_tokens", "refusal"):
            return f"stopped early: {response.stop_reason}"  # don't run a cut-off call
        if response.stop_reason != "tool_use":  # no tool asked for: this is the answer
            return "".join(b.text for b in response.content if b.type == "text")
        # Step 8: run check_stock for each tool call; an unknown SKU is an error result.
        results = []
        for block in response.content:
            if block.type == "tool_use":  # one tool_result per tool_use, tied by id
                sku = block.input["sku"]
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(STOCK[sku]) if sku in STOCK
                                else f"Unknown SKU: {sku}",  # the stock, or an error
                                "is_error": sku not in STOCK})
        messages.append({"role": "user", "content": results})  # Step 9: send the results
    return f"stopped: no answer after {max_rounds} rounds"  # the loop's safety net


# The sweep, the rule of thumb, then the tool loop.
if __name__ == "__main__":
    print(f"{'task':6}{'effort':8}{'output tokens':>14}{'seconds':>9}  stop")  # header
    for name, prompt in (("easy", EASY), ("hard", HARD)):  # Step 1: both tasks
        for effort in ("low", "medium", "high"):  # Step 2: each effort
            tokens, seconds, stop = run(prompt, effort)
            # Step 3: print the tokens and seconds next to the task and effort.
            print(f"{name:6}{effort:8}{tokens:>14}{seconds:>9.1f}  {stop}")
    # Steps 4-5: two kinds of task and the effort each one gets.
    print("\npick_effort:", {kind: pick_effort(kind) for kind in ("lookup", "plan")})
    print("tool loop:", allocate_with_tool(TOOL_TASK))  # Steps 6-9
