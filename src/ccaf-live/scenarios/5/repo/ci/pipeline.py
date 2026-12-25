"""
Walk through the review pipeline: workflow, gate, and sync or batch.

  - .github/workflows/claude-review.yml runs the review on GitHub.
  - ci/gate.py turns the review into pass or fail.
  - ci/nightly_batch.py sends the nightly work as a batch.

Run:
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

# job, does somebody wait for it,
# does it run commands or read files along the way?
JOBS = [("review before merge", True, True),
        ("tech-debt report, read next morning", False, False),
        ("test ideas, every night", False, False),
        ("fix flaky tests, every night", False, True)]


#   Good practice: Use the Message Batches API, at half the price, only for work nobody waits on that needs no tool loop; use claude -p for anything a person waits for.

#   Bad practice: Sending the pre-merge review as a batch to save money: it can take up to 24 hours, and the developer's merge waits all that time.

# choose(): picks how to run one job: claude -p now, claude -p on a schedule, or the Message Batches API.
#   def choose(...)       makes a function with this name; main() below
#                         runs it for each of the four JOBS
#   somebody_waits: bool  input: True when a person waits for the job, as
#                         for "review before merge"
#   needs_tools: bool     input: True when the job runs commands or reads
#                         files along the way: "fix flaky tests"
#   -> str                returns the choice as text, such as
#                         "Message Batches API: half the price"
def choose(somebody_waits: bool, needs_tools: bool) -> str:
    # Step 4:

    # If somebody waits for the job, we return claude -p, run now, because a batch may take 24 hours.
    if somebody_waits:
        return "claude -p, now: a batch may take 24 h"

    # Nobody waits, but if the job needs a tool loop, which a batch request can't run, we return claude -p on a schedule.
    if needs_tools:
        return "claude -p, on a schedule: needs tools"

    # Nobody waits and no tools are needed, so we return the Message Batches API, at half the price.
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
