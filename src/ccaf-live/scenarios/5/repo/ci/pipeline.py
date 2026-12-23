"""
S5.6 · The pipeline: GitHub Actions workflow, gate, sync or batch
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - `claude -p` runs in the CI job. A separate script reads its JSON and
    decides pass or fail.
  - Does somebody wait for the result? A check before a merge blocks a
    developer, so it uses normal, synchronous calls.
  - The Message Batches API costs half, but a result can take up to 24
    hours. It suits work that blocks nobody: an overnight report, a
    weekly audit. It can't run your own tools in the middle of a
    request.
  - Batch results come back in any order. custom_id matches each to its
    request.

KEY IDEAS
  - Claude reports, code decides. The gate gives the same review the
    same answer every time, and an unfinished review never passes.
  - Distractor: "move the pre-merge check to the batch API, batches
    usually finish within an hour". Wrong: usually is not a promise, and
    a developer is waiting for the merge button.
  - Distractor: "the report is read next morning, less than 24 hours
    away, so it can't be a batch". Wrong: if it comes late, nobody is
    blocked. Ask first who waits. Hours count only with a firm
    deadline: then submit at least 24 hours before it.
  - Distractor: "avoid batches, their results can't be matched to the
    requests". Wrong: that is what custom_id is for.
  - Distractor: "let the job pass when the review fails, so it blocks
    nobody". Wrong: then every outage is a green tick.

RUN
  python -m ci.pipeline          reads the workflow, gates 3 saved runs
  python -m ci.pipeline --live   gates one real review of the diff
"""

from __future__ import annotations

from ci.gate import gate
from ci.nightly_batch import build_requests
from claude_env import LIVE
from explain import explained
from review.headless import review_diff
from runner.claude_cli import ROOT, note

WORKFLOW = ROOT / ".github" / "workflows" / "claude-review.yml"

# job, does somebody wait for it, does it run commands or read files along the way?
JOBS = [("review before merge", True, True),
        ("tech-debt report, read next morning", False, False),
        ("test ideas, every night", False, False),
        ("fix flaky tests, every night", False, True)]


def choose(somebody_waits: bool, needs_tools: bool) -> str:
    # Step 4: Choose first by who is waiting. A batch promises a result within 24 hours and no sooner. That
    # can't hold up a merge, but an overnight report that comes late blocks nobody. A result with a firm
    # deadline must go in at least 24 hours before it. Work that needs a tool loop stays with claude -p as well.
    if somebody_waits:
        return "claude -p, now: a batch may take 24 h"
    if needs_tools:
        return "claude -p, on a schedule: needs tools"
    return "Message Batches API: half the price"


def show_workflow(say=print) -> None:
    lines = [line.strip() for line in WORKFLOW.read_text(encoding="utf-8").splitlines()]
    say("[1] runs on " + lines[lines.index("on:") + 1])
    note(lines[lines.index("on:") + 2])
    note("token: " + lines[lines.index("permissions:") + 1])
    start = next(i for i, line in enumerate(lines) if line.startswith("claude --bare"))
    say("[2] " + lines[start].rstrip(" \\"))
    for line in lines[start + 1:start + 6]:
        note(line.rstrip(" \\"))
    prepare = "python3 -m runner.claude_cli "  # the step before: the prompt and the rules, without notes for people
    for line in lines:
        if line.startswith(prepare):
            files, _, saved = line.removeprefix(prepare).partition(" > ")
            note(f"{saved}: {files} without notes")


def main() -> None:
    say = explained({
        1: "Every push to a pull request starts the job. Its token can only read, because somebody else wrote the code.",
        2: "The review is saved as a file. --bare skips the repository's hooks and CLAUDE.md, so the command passes the rules in.",
        3: "Claude reports, code decides. A high finding fails the check, and so does a review that didn't finish.",
        4: "Is somebody waiting? A batch costs half but can take 24 hours, so not before a merge. It can't run your tools either.",
        5: "One request per file. Results come back in any order, so custom_id says which file each one belongs to.",
    })
    show_workflow(say)

    names = ["real review"] if LIVE else ["medium_only", "one_high", "outage"]
    for name in names:
        code, annotations = gate(review_diff(f"gate/{name}"))  # with --live, one real run
        say(f"[3] {name}: exit {code}, {'check passes' if code == 0 else 'check fails'}")
        for annotation in annotations:  # one line each in the CI log, wrapped here to fit
            note(annotation)

    for job, somebody_waits, needs_tools in JOBS:
        say(f"[4] {job}\n      -> {choose(somebody_waits, needs_tools)}")

    requests = build_requests()
    say(f"[5] nightly batch: {len(requests)} requests\n      " + ", ".join(r["custom_id"] for r in requests))


if __name__ == "__main__":
    main()
