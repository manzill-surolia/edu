"""5C.06 · Server-Side Compaction (at a token threshold)

Threshold compaction runs inside ordinary requests. Once the input reaches the
trigger (at least 50,000 tokens), the API summarizes everything so far, returns a
compaction block and from then on ignores what came before it. Append
response.content as it is, never just the text, or the summary is lost. With
pause_after_compaction the API stops right after the block, so the harness can
save the summary before the answer continues.

To cross the 50k minimum, each turn pastes one day of incident log (about 20k
tokens). A run costs roughly USD 0.30 to 0.50.

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: random makes a repeatable fake log; tempfile and Path give the
# saved summaries a file on disk.
import random
import tempfile
from pathlib import Path

# The Anthropic SDK: compaction is a beta, so the requests go through client.beta.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The beta flag, and the file where each compaction summary is saved.
BETA = "compact-2026-01-12"
SUMMARY_LOG = Path(tempfile.gettempdir()) / "ccaf_5c06_summaries.txt"
# The compaction rule, sent with every request; the API applies it when input grows.
CONTEXT_MANAGEMENT = {"edits": [{
    "type": "compact_20260112",
    "trigger": {"type": "input_tokens", "value": 50_000},  # the minimum allowed
    "pause_after_compaction": True,  # stop after the block so the harness can save it
    "instructions": "Summarize this incident review. Keep every sev1 incident id, "
                    "its service and its date exactly, plus the user's open question.",
}]}
SERVICES = ["checkout", "search", "payments", "login", "catalog", "email"]  # log noise


# Builds one day of incident log: mostly noise, with two sev1 outages hidden in it.
# Seeding with the day makes each day's log the same on every run.
def day_log(day: int, lines: int = 800) -> str:
    rng = random.Random(day)
    # Routine sev2/sev3 latency blips: the bulk of the log (about 20k tokens a day).
    rows = [f"2026-09-0{day} {rng.randrange(24):02d}:{rng.randrange(60):02d} "
            f"INC-{day}{i:03d} sev{rng.choice([2, 3, 3, 3])} "  # mostly sev3
            f"{rng.choice(SERVICES)}: latency above SLO, auto-recovered after retry"
            for i in range(lines)]
    for i in (17, 404):  # two real outages hidden in the noise
        rows[i] = (f"2026-09-0{day} 03:1{i % 10} INC-{day}{i:03d} sev1 payments: card "
                   "authorisations failing, failover to secondary processor")
    return "\n".join(rows)


# Sends the conversation and returns Claude's answer. If the API paused after a
# compaction, it saves the summary and sends again to finish the same turn.
def send(messages: list):
    response = client.beta.messages.create(
        model=MODEL, max_tokens=8000, betas=[BETA], messages=messages,  # every day so far
        context_management=CONTEXT_MANAGEMENT, output_config={"effort": "low"},
        cache_control={"type": "ephemeral"})  # earlier days are read from cache
    # APPEND THE WHOLE CONTENT: it may hold the compaction block.
    messages.append({"role": "assistant", "content": response.content})
    if response.stop_reason == "compaction":  # paused right after the block
        summary = response.content[0].content  # the block's summary text
        # Keep a durable copy of what the summary kept, outside the conversation.
        with SUMMARY_LOG.open("a", encoding="utf-8") as f:
            f.write(summary + "\n---\n")  # keep a durable copy of what was kept
        print(f"  compacted; summary saved to {SUMMARY_LOG}:\n  {summary[:300]!r}")
        return send(messages)  # continue the same turn after the block
    # A normal reply: show where the tokens went, then return the answer text.
    u = response.usage  # token counts for this request
    print(f"  (input {u.input_tokens:,}, cache read {u.cache_read_input_tokens or 0:,}"
          f", cache write {u.cache_creation_input_tokens or 0:,}, output "
          f"{u.output_tokens:,})")
    # The answer: the text blocks only.
    return "".join(b.text for b in response.content if b.type == "text")


# Three days of logs push the input past the trigger; the final question needs
# facts from all three days, so it shows what the summary kept.
if __name__ == "__main__":
    SUMMARY_LOG.unlink(missing_ok=True)  # start with an empty summary file
    messages = []
    # One turn per day: paste the day's log and ask for its sev1 incidents.
    for day in (1, 2, 3):
        messages.append({"role": "user", "content": f"Incident log, day {day}:\n"
                         f"{day_log(day)}\n\nList today's sev1 incidents."})  # ~20k tokens
        print(f"day {day}:")
        print(" ", send(messages)[:300])
    # Days 1 and 2 may now exist only as a summary: can Claude still answer?
    messages.append({"role": "user", "content": "Across all three days, list every "
                     "sev1 incident id. Which service failed most?"})
    print("final question:")
    print(" ", send(messages))  # needs facts from all three days
