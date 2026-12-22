"""
Topic 3.5 · Chain-of-thought and extended thinking
Domain 3 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Chain-of-thought (CoT) in the prompt ("think step by step in <thinking>,
    then answer in <answer>") versus the model's built-in extended thinking.
  - When reasoning helps (multi-step maths, planning, analysis with trade-
    offs) and when it only adds cost and latency (lookup, classification).
  - Today's controls: adaptive thinking plus the effort level.
  - Separating the reasoning from the final answer so only the answer is
    shown or parsed.

KEY IDEAS
  - Current models think adaptively: thinking={"type": "adaptive"} (or omit
    it). The model decides how much to think; you steer the overall depth
    and token spend with output_config={"effort": "low" ... "max"}.
  - LEGACY: thinking={"type": "enabled", "budget_tokens": N} was the older
    API. It is rejected (400) on current models such as Opus 5.6; the exam
    concept "a thinking budget" now maps to effort.
  - Thinking text is returned as a summary or omitted (display setting); the
    raw chain of thought is never exposed. Pass thinking blocks back
    unchanged in multi-turn tool loops.
  - Manual CoT in tags is still useful: on routes where you lower effort, or
    when you want the reasoning in a field your code can log or grade.
  - Distractors: "always use max effort" (cost and latency for no gain on
    easy tasks); "ask for step-by-step reasoning AND parse the whole reply as
    JSON" (reasoning text breaks the parse unless it is separated).

RUN
  python 05_thinking.py --offline   # prints the two request shapes, parses a scripted reply
  python 05_thinking.py
"""
import json
import os
import re
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

PROBLEM = """A warehouse ships 1,240 orders a day. 3.5% need a second shipment
because of a missing item. Each second shipment costs $7.80. A packing check
would cut the rate to 1.2% and costs $0.15 per order. Is the check worth it
per day, and by how much?"""

# ---------------------------------------------------------------------------
# Option A: built-in extended thinking.
#   - "adaptive" lets the model decide when and how long to think.
#   - "display": "summarized" returns a readable summary of the reasoning;
#     the default on current models is "omitted" (empty thinking text).
#   - effort is the dial: "high" for a multi-step calculation like this one.
# ---------------------------------------------------------------------------
REQUEST_THINKING = {
    "model": MODEL,
    "max_tokens": 16000,
    "thinking": {"type": "adaptive", "display": "summarized"},
    "output_config": {"effort": "high"},
    "messages": [{"role": "user", "content": PROBLEM}],
}

# ---------------------------------------------------------------------------
# Option B: prompted chain-of-thought at low effort. The reasoning goes into
# <work> so it can be logged or graded, and the final figure into <answer>
# so code reads only that. Useful on cheap, high-volume routes where you
# keep effort low but still want visible working for audits.
# ---------------------------------------------------------------------------
REQUEST_PROMPTED_COT = {
    "model": MODEL,
    "max_tokens": 4000,
    "output_config": {"effort": "low"},
    "messages": [{
        "role": "user",
        "content": PROBLEM + "\n\nWork through the numbers step by step inside <work>, "
                             "then give only the daily saving in dollars inside <answer>.",
    }],
}

# For reference only: the legacy shape. Sending this to a current model
# returns HTTP 400 because budget_tokens has been removed.
LEGACY_DO_NOT_SEND = {"thinking": {"type": "enabled", "budget_tokens": 8000}}


def expected_saving() -> float:
    # The ground truth, computed in code, so an eval can grade either option.
    orders, cost = 1240, 7.80
    before = orders * 0.035 * cost
    after = orders * 0.012 * cost + orders * 0.15
    return round(before - after, 2)


def read_answer(text: str) -> float | None:
    m = re.search(r"<answer>\s*\$?([-\d.,]+)", text)
    return float(m.group(1).replace(",", "")) if m else None


SCRIPTED = "<work>before 43.4*7.80=338.52; after 14.88*7.80+186=302.06</work><answer>$36.46</answer>"


def main() -> None:
    offline = "--offline" in sys.argv or not os.environ.get("ANTHROPIC_API_KEY")
    print("expected daily saving:", expected_saving())
    print("Option A request:", json.dumps(REQUEST_THINKING)[:300], "...")
    if offline:
        print("Option B parsed from scripted reply:", read_answer(SCRIPTED))
        return

    import anthropic

    client = anthropic.Anthropic()
    a = client.messages.create(**REQUEST_THINKING)
    for block in a.content:
        # Thinking blocks come first; text blocks hold the answer.
        if block.type == "thinking":
            print("[thinking summary]", block.thinking[:400])
        elif block.type == "text":
            print("[answer A]", block.text)
    print("output tokens A:", a.usage.output_tokens)

    b = client.messages.create(**REQUEST_PROMPTED_COT)
    text_b = "".join(x.text for x in b.content if x.type == "text")
    print("[answer B]", read_answer(text_b), "| output tokens B:", b.usage.output_tokens)


if __name__ == "__main__":
    main()
