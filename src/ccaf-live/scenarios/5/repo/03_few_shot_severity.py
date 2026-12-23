"""
S5.3 · Few-shot examples and severity levels that stay put
Scenario 5 · Claude Code for Continuous Integration

WHAT THE EXAM TESTS
  - Define each severity level with a code example, so the same problem gets the same level every time.
  - Use 2-4 examples aimed at the unclear cases. Each says why this answer and not the likely other one.
  - Include an example of acceptable code. It shows Claude where to stay quiet.

EXAM TRAP
  Adding more adjectives ("critical means very serious") when severity jumps around between runs. Examples
  of the borderline cases fix it. Examples of the easy cases teach nothing.

RUN
  python 03_few_shot_severity.py          saved replies, no key needed
  python 03_few_shot_severity.py --live   four real `claude -p` runs
"""

from __future__ import annotations

from claude_cli import LIVE, SOURCE, ask

TASK = "Rate each code snippet on stdin: high, medium, low, or none if a reviewer should say nothing."

# Step 1: One real line of code per level. "high" is now something to compare with, not a feeling.
RUBRIC = """
<severity>
high: wrong money, lost data or a security hole.    refund(order.total * 100)  # total is already in cents
medium: wrong in an edge case, or fails loudly.     average = sum(times) / len(times)  # times can be empty
low: works today, will mislead the next developer.  MAX_RETRIES = 3  # used as the timeout in seconds
</severity>"""

# Step 2: Examples for the cases that are hard to call. Each gives its reason against the neighbouring
# level, which is what Claude can carry over to code it hasn't seen. The last one is a "say nothing".
EXAMPLES = """
<examples>
<example>
<code>try: send_receipt(order)
except Exception: pass</code>
<severity>medium</severity>
<why>The customer never gets the receipt and nobody finds out. Not high: the payment itself is correct.</why>
</example>
<example>
<code>for attempt in range(3): gateway.charge(card, amount)</code>
<severity>high</severity>
<why>It charges three times. Not medium: this is the normal path, not an edge case.</why>
</example>
<example>
<code>rate = RATES.get(country, DEFAULT_RATE)  # finance: unknown countries use the default rate</code>
<severity>none</severity>
<why>The fallback is deliberate and says who decided it. Without that note it would be medium.</why>
</example>
</examples>"""

# New snippets, not the examples above: testing on the examples would only show that Claude can copy.
# The expected levels are the team's own decision.
SNIPPETS = {
    "A": ("latest = orders[-1]  # orders can be empty for a new customer", "medium"),
    "B": ("try: bank.refund(order)\nexcept TimeoutError: order.status = 'refunded'", "high"),
    "C": ("timeout = config.get('timeout', 30)  # ops runbook: 30 s when not set", "none"),
}

SCHEMA = {
    "type": "object",
    "properties": {"ratings": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string", "enum": list(SNIPPETS)},
                       "severity": {"type": "string", "enum": ["high", "medium", "low", "none"]},
                       "why": {"type": "string"}, "fix": {"type": ["string", "null"]}},
        "required": ["id", "severity", "why", "fix"], "additionalProperties": False}}},
    "required": ["ratings"], "additionalProperties": False,
}


def rate(prompt: str, replay: str) -> dict[str, str]:
    code = "\n\n".join(f"[{key}]\n{snippet}" for key, (snippet, _) in SNIPPETS.items())
    ratings = ask(prompt, SCHEMA, replay, stdin=code)["structured_output"]["ratings"]
    return {r["id"]: r["severity"] for r in ratings}


def main() -> None:
    print("[1] rubric: 3 levels, one line of code each")
    print("[2] 3 examples: medium, high, and one 'none'")

    prompts = {"task only": TASK, "rubric + examples": TASK + RUBRIC + EXAMPLES}
    for name, prompt in prompts.items():
        # Step 3: Rate the same new snippets twice with each prompt. One run can't show whether the levels
        # are stable, because a single answer always looks reasonable.
        slug = "plain" if prompt == TASK else "fewshot"
        runs = [rate(prompt, f"s3_{slug}_{n}") for n in (1, 2)]
        print(f"[3] {name}, 2 runs ({SOURCE}):")
        for key in SNIPPETS:
            print(f"      {key}: " + " / ".join(run.get(key, "missing") for run in runs))

        # Step 4: Two checks. Stable means both runs agree; right means they agree on the team's level.
        # A prompt can be perfectly stable and still wrong, so look at both.
        stable = sum(runs[0].get(key) == runs[1].get(key) for key in SNIPPETS)
        right = sum(all(run.get(key) == level for run in runs) for key, (_, level) in SNIPPETS.items())
        print(f"[4]   same level twice: {stable} of {len(SNIPPETS)}, team's level twice: {right} of {len(SNIPPETS)}")
    if not LIVE:
        print("\nThese replies were written for this page. Use --live\nto measure your own prompt, with more than two runs.")


if __name__ == "__main__":
    main()
