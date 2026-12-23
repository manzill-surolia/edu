"""
S5.6 · The pipeline: GitHub Actions workflow, gate, and sync or batch
Scenario 5 · Claude Code for Continuous Integration

WHAT THE EXAM TESTS
  - `claude -p` runs in the CI job. A separate script reads its JSON and decides pass or fail.
  - A check that someone waits for uses normal, synchronous calls.
  - The Message Batches API costs half, but a result can take up to 24 hours. It suits overnight and
    weekly jobs, and it can't run a tool loop inside a request.

EXAM TRAP
  Moving the pre-merge check to the batch API to save money, because "batches usually finish within an
  hour". Usually is not a promise, and a developer is waiting for the merge button.

RUN
  python 06_pipeline/run.py          reads the workflow, gates three saved runs, no key needed
  python 06_pipeline/run.py --live   gates one real `claude -p` review of pr/change.diff
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from claude_cli import LIVE, PR, ask, load_schema, note, run  # noqa: E402
from gate import gate  # noqa: E402
from nightly_batch import build_requests  # noqa: E402

# job, hours until someone needs the result, must it run commands or read files along the way?
JOBS = [("review before merge", 0.2, False),
        ("test ideas, every night", 24, False),
        ("tech-debt report, weekly", 72, False),
        ("fix flaky tests, every night", 24, True)]


def choose(hours: float, needs_tools: bool) -> str:
    # Step 4: Choose by who is waiting. A batch ends within 24 hours and no sooner is promised, so anything
    # needed earlier stays synchronous. Work that needs a tool loop stays with claude -p as well.
    if hours < 24:
        return "claude -p, now: a batch may take 24 h"
    if needs_tools:
        return "claude -p, on a schedule: needs tools"
    return "Message Batches API: half the price"


def main() -> None:
    workflow = (HERE / ".github" / "workflows" / "claude-review.yml").read_text(encoding="utf-8")
    lines = [line.strip() for line in workflow.splitlines()]
    print("[1] runs on " + lines[lines.index("on:") + 1])
    note(lines[lines.index("on:") + 2])
    note("token: " + lines[lines.index("permissions:") + 1])
    start = next(i for i, line in enumerate(lines) if line.startswith("claude --bare"))
    print("[2] " + lines[start][:44] + "...")
    for line in lines[start + 2:start + 7]:
        note(line.rstrip(" \\"))

    if LIVE:
        prompt = "Review the pull request diff on stdin with the review criteria in CLAUDE.md."
        diff = (PR / "change.diff").read_text(encoding="utf-8")
        reviews = {"real review": ask(prompt, load_schema("findings"), "", stdin=diff, cwd=PR, check=False)}  # the gate judges it
    else:
        reviews = {name: run([], f"s6_{name}") for name in ("medium_only", "one_high", "outage")}
    for name, envelope in reviews.items():
        code, annotations = gate(envelope)
        print(f"[3] {name}: exit {code}, {'check passes' if code == 0 else 'check fails'}")
        for annotation in annotations:  # one line each in the CI log, wrapped here to fit
            note(annotation)

    for job, hours, needs_tools in JOBS:
        print(f"[4] {job}\n      -> {choose(hours, needs_tools)}")

    requests = build_requests()
    print(f"[5] nightly batch: {len(requests)} requests\n      " + ", ".join(r["custom_id"] for r in requests))


if __name__ == "__main__":
    main()
