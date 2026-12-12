"""5C.02 · Designing a Healthy Scratchpad — Hygiene and Limits

Problem: A scratchpad that only grows becomes noise. It is read every session, so
undated and stale log lines, repeated decisions, answered questions and stray
blocks cost tokens each time and bury the current state. The sample scratchpad has
all of these and is over its size cap.

Solution: This linter enforces four blocks (dated log, decisions, current state,
open questions) and a size cap. It then prunes: old log entries are archived,
closed questions dropped and repeated decisions merged. Decisions that have held
for weeks are moved out as CLAUDE.md candidates: stable rules go in CLAUDE.md, the
scratchpad keeps what still changes. Lines from unknown blocks are listed for a
person to place.

Flow:
  Lint:   parse the ## blocks -> flag missing or unknown blocks -> flag undated, duplicate, too big
  Prune:  archive old log -> merge or promote decisions -> drop answered questions -> park stray blocks
  Report: rebuild the four blocks -> lint again -> print CLAUDE.md candidates

Run: python 5C.02.py (offline, standard library only).
"""

# Standard library only: re matches dated lines; date and timedelta measure their age.
import re
from datetime import date, timedelta

# The rules. TODAY is fixed so the demo prints the same result on every run.
TODAY = date(2026, 10, 2)
BLOCKS = ("Log", "Decisions", "Current state", "Open questions")  # the only blocks allowed
MAX_CHARS = 800  # the scratchpad is read every session: keep it cheap
KEEP_LOG_DAYS, KEEP_LOG_ENTRIES = 14, 6  # the log keeps two weeks, six lines at most
STABLE_AFTER = timedelta(days=21)  # a decision this old is a rule, not state
DATED = re.compile(r"^- (\d{4}-\d{2}-\d{2}):? (.*)$")  # "- 2026-09-03: text"; [1] date, [2] text

# A scratchpad that has only grown: a long log with one undated line, a repeated
# decision, answered questions, an unknown "## Misc" block, and 964 chars (cap 800).
SCRATCHPAD = """\
## Log
- 2026-08-20 Set up the ingest worker skeleton
- 2026-08-27 Tried pandas for parsing; too slow on 2 GB files (dead end)
- 2026-09-03 Switched the parser to pyarrow
- 2026-09-10 Added retry to the S3 download
- 2026-09-18 Fixed the timezone bug in the daily rollup
- 2026-09-24 Wrote tests for the rollup
- 2026-09-29 Profiled the dedupe step: 40% of runtime
- 2026-10-01 Started a hash-based dedupe
- Reviewed the PR from Sam
## Decisions
- 2026-09-03: Use pyarrow, not pandas, for parsing
- 2026-09-03: Use pyarrow, not pandas, for parsing
- 2026-09-05: All timestamps are UTC end to end
- 2026-09-30: Dedupe key is (source_id, event_ts)
## Current state
Hash dedupe is half done: dedupe.py has the key function, no tests yet.
Branch: feat/hash-dedupe.
## Open questions
- [x] Do we keep raw files after parsing? (yes, 30 days)
- [ ] Should late events (> 48 h) be dropped or quarantined?
- [x] Which Python version? (3.14)
## Misc
- Sam prefers small PRs
"""  # the input: lint finds its problems, prune cleans it


# Splits the text into {block name: its non-empty lines}, keyed by the "## " headings.
def parse(text: str) -> dict[str, list[str]]:
    blocks, current = {}, None
    for line in text.splitlines():
        # A heading starts a new block; the lines after it belong to that block.
        if line.startswith("## "):
            current = line[3:].strip()
            blocks[current] = []
        # Other non-empty lines go into the current block.
        elif current and line.strip():
            blocks[current].append(line)
    return blocks


# Lists every hygiene problem; an empty list means the scratchpad is healthy.
def lint(text: str) -> list[str]:
    blocks, issues = parse(text), []  # Step 1: parse the ## blocks
    # Step 2: exactly the four blocks; anything else should be folded into one of them.
    issues += [f"missing block: {b}" for b in BLOCKS if b not in blocks]
    issues += [f"unknown block: {b} (fold it into one of the four)"
               for b in blocks if b not in BLOCKS]
    # Step 3: every log entry carries a date, so its age can be judged.
    issues += [f"undated log entry: {line!r}" for line in blocks.get("Log", [])
               if not DATED.match(line)]
    # A decision written twice is noise.
    decisions = blocks.get("Decisions", [])
    issues += [f"duplicate decision: {d!r}" for d in set(decisions)
               if decisions.count(d) > 1]
    # The whole file is read every session, so its size has a hard cap.
    if len(text) > MAX_CHARS:
        issues.append(f"size {len(text)} chars > cap {MAX_CHARS}")
    return issues


# Cleans the scratchpad. Returns the pruned text plus what was taken out: archived
# log lines, decisions to promote to CLAUDE.md, and lines with no block to go in.
def prune(text: str) -> tuple[str, list[str], list[str], list[str]]:
    blocks = parse(text)
    archived, promote, homeless = [], [], []
    # Step 4 - LOG: keep recent, dated entries only; older ones go to the archive file.
    log = []
    for line in blocks.get("Log", []):
        m = DATED.match(line)
        # Dated and within KEEP_LOG_DAYS: it stays in the log.
        if m and TODAY - date.fromisoformat(m[1]) <= timedelta(days=KEEP_LOG_DAYS):
            log.append(line)
        else:
            archived.append(line)  # too old, or undated: to the archive
    # Even recent entries are capped: only the newest KEEP_LOG_ENTRIES stay.
    archived += log[:-KEEP_LOG_ENTRIES]
    log = log[-KEEP_LOG_ENTRIES:]
    # Step 5 - DECISIONS: merge duplicates; promote the ones that have held for weeks.
    decisions = []
    for line in dict.fromkeys(blocks.get("Decisions", [])):  # drops repeats, keeps order
        m = DATED.match(line)
        # Held for STABLE_AFTER or longer: a stable rule, so a CLAUDE.md candidate.
        if m and TODAY - date.fromisoformat(m[1]) >= STABLE_AFTER:
            promote.append(m[2])
        else:
            decisions.append(line)  # still recent: it stays in the scratchpad
    # Step 6 - OPEN QUESTIONS: answered ones are no longer questions.
    questions = [q for q in blocks.get("Open questions", [])
                 if not q.startswith("- [x]")]
    # Step 7 - UNKNOWN BLOCKS: a person decides where these lines belong.
    for name, lines in blocks.items():
        if name not in BLOCKS:
            homeless += [f"{line.removeprefix('- ')} (from ## {name})"  # note its block
                         for line in lines]
    # Step 8: rebuild from the four blocks only, in their fixed order.
    body = {"Log": log, "Decisions": decisions,
            "Current state": blocks.get("Current state", []),  # kept as it is
            "Open questions": questions}
    # Each block becomes its heading followed by its lines.
    out = "".join(f"## {name}\n" + "".join(f"{line}\n" for line in lines)
                  for name, lines in body.items())
    return out, archived, promote, homeless


# Lint the grown scratchpad, prune it, lint it again and show what was taken out.
if __name__ == "__main__":
    print(f"BEFORE: {len(SCRATCHPAD)} chars")
    for issue in lint(SCRATCHPAD):  # Steps 1-3 on the original
        print(f"  lint: {issue}")
    # Steps 4-8: prune, keeping what came out so a person can see it.
    pruned, archived, promote, homeless = prune(SCRATCHPAD)
    # Step 9: lint again; the pruned scratchpad should have no issues.
    print(f"\nAFTER: {len(pruned)} chars, lint issues: {lint(pruned) or 'none'}")
    print(f"  archived {len(archived)} old or undated log entries")
    # Step 10: stable decisions are CLAUDE.md candidates; homeless lines need a person.
    for rule in promote:
        print(f"  CLAUDE.md candidate: {rule}")
    for line in homeless:  # lines from unknown blocks
        print(f"  needs a home: {line}")
    print("\n" + pruned)  # the cleaned scratchpad
