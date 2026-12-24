"""
S5.4 · A pass per file, a pass across files, an independent reviewer
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Many files in one prompt means uneven attention: detailed notes on
    some, bugs missed in others, and contradictions. Review each file
    alone, then review how they fit together.
  - That is prompt chaining: fixed steps, for work you can predict. An
    open-ended task ("add tests to a legacy codebase") needs a plan that
    adapts to what each step finds.
  - The session that wrote the code, or the review, is a poor judge of
    it: it still holds the reasoning that led there. A fresh session has
    only the code.
  - A confidence next to each verdict lets you send the doubtful ones to
    a person.

KEY IDEAS
  - Each plain `claude -p` is a new session. Only --continue or --resume
    would carry the first reviewer's reasoning over.
  - Distractor: "use a model with a larger context window". Wrong: the
    files already fit. The problem is attention, not space.
  - Distractor: "add 'now check your own work' to the same session".
    Wrong: it tends to agree with itself. Independence needs a new
    session.
  - Distractor: "give the pass across files the earlier findings, so it
    doesn't repeat them". Wrong: it leans on what was already found.
    Send only the code, and remove repeats afterwards.
  - Distractor: "review everything three times and keep what two runs
    agree on". Wrong: that drops real bugs that only one of the runs
    noticed.

RUN
  python -m review.multi_pass          saved replies, no key needed
  python -m review.multi_pass --live   five real `claude -p` runs
"""

from __future__ import annotations

import json
from pathlib import PurePosixPath

from claude_env import LIVE
from explain import explained
from review.headless import ask
from review.sources import FIRST_PUSH, as_text, labelled, python_files
from runner.claude_cli import SOURCE, load_prompt, load_schema, note


def same_finding(a: dict, b: dict) -> bool:
    return all(a[k] == b[k] for k in ("file", "line", "category"))


class Review:
    """The findings so far, and the session each run had. Every pass works from the same rules: it runs in the
    shop's folder, which loads shop/CLAUDE.md, and gets REVIEW.md."""

    def __init__(self, say=print) -> None:
        self.say = say
        self.findings: list[dict] = []
        self.sessions: list[str] = []

    def one_pass(self, prompt: str, replay: str, code: str) -> None:
        envelope = ask(prompt, load_schema("findings"), f"multi_pass/{replay}", stdin=code, cwd=FIRST_PUSH,
                       review_rules=True)
        self.sessions.append(envelope["session_id"])
        for finding in envelope["structured_output"]["findings"]:
            if any(same_finding(finding, earlier) for earlier in self.findings):
                continue  # a repeat: removed here, so no pass has to know what the others found
            self.findings.append({"id": f"R{len(self.findings) + 1}", **finding})
            note(f"{self.findings[-1]['id']} {finding['file']}:{finding['line']} {finding['issue']}")

    def claims(self, *fields: str) -> str:
        return json.dumps([{k: f[k] for k in fields} for f in self.findings])

    def pass_per_file(self, files: list[str]) -> None:
        for file in files:
            # Step 1: One run per changed file, and it sees only that file. Every file gets full attention, and
            # the prompt keeps this pass away from guesses about files it can't see.
            self.say(f"[1] {file} alone ({SOURCE})")
            code = labelled(FIRST_PUSH, file, numbers=True)
            self.one_pass(load_prompt("one_file"), PurePosixPath(file).stem, code)

    def pass_across_files(self, files: list[str]) -> None:
        # Step 2: Then one run about the joins: units, return values and errors that cross from file to file.
        # It gets the code and nothing else. With the first findings in its prompt it would look at the same places.
        self.say("[2] all files together, only how they connect")
        self.one_pass(load_prompt("across_files"), "across", as_text(FIRST_PUSH, files, numbers=True))

    def verify(self, files: list[str]) -> dict[str, dict]:
        # Step 3: A new session checks each finding against the code. Every plain `claude -p` starts fresh; only
        # --continue or --resume would carry the first reviewer's reasoning over.
        prompt = f"{load_prompt('verify')} {self.claims('id', 'file', 'line', 'issue')}"
        code = as_text(FIRST_PUSH, files, numbers=True)
        checked = ask(prompt, load_schema("verdicts"), "multi_pass/verify", stdin=code, cwd=FIRST_PUSH)
        self.sessions.append(checked["session_id"])
        self.say(f"[3] independent check: {len(self.sessions)} runs, {len(set(self.sessions))} different sessions")
        return {v["id"]: v for v in checked["structured_output"]["verdicts"]}


NO_VERDICT = {"verdict": "missing", "confidence": "low", "why": "no verdict returned"}


def route(verdict: dict) -> str:
    # Step 4: Confirmed with high confidence is posted, rejected with high confidence is dropped, and
    # everything in between goes to a person. A finding with no verdict is doubtful, never rejected.
    if verdict["confidence"] != "high":
        return "ask a person"
    return {"confirmed": "post", "rejected": "drop"}[verdict["verdict"]]


def main() -> None:
    say = explained({
        1: "Each file gets its own run and full attention. With many files in one prompt, some bugs can slip through.",
        2: "Some bugs sit between files: each one looks fine, but they don't fit together. This run looks only for those.",
        3: "A reviewer is a poor judge of its own work. A new session, without the earlier reasoning, checks every finding.",
        4: "Only a sure verdict is acted on: confirmed is posted, rejected is dropped. Anything doubtful goes to a person.",
    })

    files, review = python_files(FIRST_PUSH), Review(say)
    review.pass_per_file(files)
    review.pass_across_files(files)
    verdicts = review.verify(files)
    for finding in review.findings:
        v = verdicts.get(finding["id"], NO_VERDICT)
        say(f"[4] {finding['id']} {v['verdict']}, {v['confidence']} -> {route(v)}")
        note(v["why"])
    if not LIVE:
        print("\nThe replies were written for this page, but the bugs\n"
              "in shop/first_push/ are real. Use --live to see which\nones Claude finds.")


if __name__ == "__main__":
    main()
