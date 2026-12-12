"""5C.06 · Server-Side Compaction (on demand)

Problem: A long conversation designing an on-call rota resends its whole history
on every request, so each turn costs more and the context keeps filling up, yet
every name, rule, number and decision agreed earlier must survive.

Solution: With on-demand compaction your code decides when to compact, and the API
writes the summary. After each turn the loop adds up the last response's tokens.
Past a limit it sends the conversation again with compaction={"type": "summarize"}
and instructions saying what must survive. The reply is one signed compaction
block (stop_reason "compaction"). It replaces every message it summarized and goes
first in every later request. Context editing (clear_tool_uses_20250919) is the
lighter alternative: it clears old tool results instead of summarizing.

Flow:
  Each turn:  append the question -> Claude replies -> add up the tokens ↺
  Over limit: resend with compaction -> got a compaction block? -> block replaces the history

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# The Anthropic SDK: compaction is a beta, so the requests go through client.beta.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The beta flag, the token limit that triggers a compaction, and the conversation's role.
BETA = "compact-2026-09-04"  # on the compaction request and on every later request
COMPACT_AT = 1500  # deliberately low so a short demo compacts; set near your budget
SYSTEM = "You help design an on-call rota for a 9-person support team. Be brief."
# What the summary must keep; the API follows these instructions when it summarizes.
INSTRUCTIONS = ("Summarize this rota design conversation. Keep every name, number, "
                "rule and decision exactly, and the user's latest open request. Do "
                "not call tools; reply with the summary text only.")

# Seven user turns. Names, rules and pay rates arrive early; the last turns need them.
QUESTIONS = [
    "The team: Ana, Ben, Chloe, Dev, Eli, Fay, Gus, Hana, Ivo. Week-long shifts, "
    "one primary and one secondary. Propose a 9-week rotation.",
    "Nobody may be primary two weeks in a row. Does your rota hold?",  # a rule
    "Hana is on leave in weeks 4 and 5. Adjust.",
    "Pay: EUR 300 per primary week, EUR 120 per secondary week. Total per person?",
    "Add a rule: the secondary becomes next week's primary. Rebuild the rota.",  # a rule
    "List every rule we have agreed so far.",
    "Who is primary in week 5, and what is Hana's total pay?",  # needs early facts
]


# Counts the tokens the next request will resend.
def tokens(usage) -> int:
    """The next request resends this reply too, so count input and output."""
    return (usage.input_tokens + (usage.cache_read_input_tokens or 0)
            + (usage.cache_creation_input_tokens or 0) + usage.output_tokens)


# Ask each question in turn; once a reply crosses the limit, compact on demand.
if __name__ == "__main__":
    history = []
    for turn, question in enumerate(QUESTIONS, start=1):
        history.append({"role": "user", "content": question})  # Step 1: the question
        # Step 2: Claude replies from the history (which may start with a compaction block).
        response = client.beta.messages.create(
            model=MODEL, max_tokens=8000, system=SYSTEM, betas=[BETA],
            output_config={"effort": "low"}, messages=history)
        history.append({"role": "assistant", "content": response.content})  # keep it
        used = tokens(response.usage)  # Step 3: add up the tokens
        reply = "".join(b.text for b in response.content if b.type == "text")
        print(f"turn {turn} ({used:,} tokens): {reply[:100]!r}")

        # Over the limit, and more questions to come: compact now.
        if used > COMPACT_AT and turn < len(QUESTIONS):
            # Step 4: resend the history with compaction on; the API writes the summary.
            summary = client.beta.messages.create(  # same model, system and tools
                model=MODEL, max_tokens=8000, system=SYSTEM, betas=[BETA],
                messages=history,
                compaction={"type": "summarize", "instructions": INSTRUCTIONS})
            # Billed under usage.iterations; the top-level counts are zero here.
            cost = sum(i.input_tokens + i.output_tokens
                       for i in summary.usage.iterations or [])
            # Step 5: only a "compaction" stop means the block can be used.
            if summary.stop_reason != "compaction":  # check before using the block
                print(f"  no summary ({summary.stop_reason}); try after next turn")
                continue
            # Step 6 - THE SWAP: the block replaces everything it summarized and goes first.
            history = [{"role": "assistant", "content": summary.content}]
            print(f"  compacted before turn {turn + 1} ({cost:,} tokens billed): "
                  f"{summary.content[0].content[:160]!r}")
