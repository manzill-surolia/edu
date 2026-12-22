"""
Topic 3.1 · Clarity, specificity, and instruction design
Domain 3 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Turning a vague request into one with a goal, an audience, constraints and
    a definition of done.
  - Explaining WHY a rule exists, so the model can generalise it to cases the
    rule does not name.
  - Saying what to do rather than only what not to do.
  - Ordering: put long documents first and the question last.

KEY IDEAS
  - Treat the model as a brilliant new colleague with no context. Anything you
    would have to explain to that colleague must be in the prompt.
  - Specific beats emphatic. "IMPORTANT!!! be concise" is weaker than
    "Answer in at most 3 bullet points, each under 20 words".
  - A reason travels further than a rule: "no ellipses, because a text-to-speech
    engine will read this aloud" also stops other unreadable symbols.
  - Distractors: "add more capital letters / MUST", "make the prompt shorter so
    it is clearer", "raise temperature for creativity" (and on current models
    temperature is not even accepted).

RUN
  python 01_clarity_and_specificity.py --offline   # prints both prompts, scores them
  python 01_clarity_and_specificity.py             # calls the API with both
"""
import os
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

# ---------------------------------------------------------------------------
# The vague prompt. It names a task but leaves every decision to the model:
# who reads the summary? how long? what counts as "important"? what format?
# The model will fill each gap with a guess, and guesses vary run to run.
# ---------------------------------------------------------------------------
VAGUE = "Summarise this incident report. Be concise and professional!!!"

# ---------------------------------------------------------------------------
# The specific prompt. Each line closes one of the gaps above:
#   - goal and audience (on-call lead deciding whether to page someone)
#   - the reason behind the length limit (read on a phone during an incident)
#   - the exact output shape, stated positively ("write ...", not "don't ...")
#   - what to do when information is missing (say "unknown", don't invent)
#   - a definition of done the reader can check
# ---------------------------------------------------------------------------
SPECIFIC = """You are summarising an incident report for the on-call lead, who
will read it on a phone and decide within a minute whether to page another team.

Write exactly three lines:
Impact: <who or what is affected, with numbers if the report gives them>
Cause: <the most likely cause, or "unknown" if the report does not say>
Next step: <one action, naming the team that should take it>

Keep each line under 25 words, because the lead reads it on a lock screen.
If the report does not support a line, write "unknown" rather than guessing:
a wrong cause sends the wrong team."""

REPORT = """<report>
14:02 checkout latency p99 rose from 300ms to 4.1s. 18% of payments timed out.
Deploy 7f3a of payments-api went out at 13:58. Rollback started 14:10.
</report>"""

# ---------------------------------------------------------------------------
# A tiny offline "prompt linter". It does not replace an eval (topic 3.11),
# but it makes the checklist above concrete: does the prompt state an
# audience, an output format, a length, a reason, and a missing-data rule?
# ---------------------------------------------------------------------------
CHECKS = {
    "audience": ["for the", "reader", "will read"],
    "output format": ["write exactly", "format", "lines:"],
    "length limit": ["under", "at most", "words"],
    "a reason (because ...)": ["because", " so that", "since"],
    "missing-data rule": ["unknown", "if the report does not", "rather than guessing"],
}


def lint(prompt: str) -> list[str]:
    """Return the checklist items the prompt covers."""
    low = prompt.lower()
    return [name for name, cues in CHECKS.items() if any(c in low for c in cues)]


def build_request(instructions: str) -> dict:
    # -----------------------------------------------------------------------
    # Long material first, the instruction after it. With long documents the
    # model answers better when the question comes last (see topic 5.2 on
    # lost-in-the-middle). The report sits in <report> tags (topic 3.3) so it
    # reads as data, not as more instructions.
    # -----------------------------------------------------------------------
    return {
        "model": MODEL,
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": f"{REPORT}\n\n{instructions}"}],
    }


def main() -> None:
    offline = "--offline" in sys.argv or not os.environ.get("ANTHROPIC_API_KEY")
    for name, prompt in (("vague", VAGUE), ("specific", SPECIFIC)):
        covered = lint(prompt)
        print(f"== {name} prompt: covers {len(covered)}/{len(CHECKS)}: {', '.join(covered) or 'nothing'}")
        if offline:
            continue
        import anthropic  # imported here so the offline demo needs no package

        client = anthropic.Anthropic()
        reply = client.messages.create(**build_request(prompt))
        if reply.stop_reason != "end_turn":
            print(f"   stopped early: {reply.stop_reason}")
            continue
        print("".join(b.text for b in reply.content if b.type == "text"))
    if offline:
        print("\n(offline: no API call made; the specific prompt is what you would send)")


if __name__ == "__main__":
    main()
