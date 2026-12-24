"""
Review a push in passes: one per file, one across files, then a check.

Every pass runs in the shop's folder with REVIEW.md, from the same rules.
  - Repeats are removed in code, so no pass needs the others' findings.
  - A new session checks every finding; only sure verdicts are acted on.

Run:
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
            # Step 1: Split large multi-file reviews into focused per-file passes for local issues.
            #
            #   Automated code reviews often get a whole pull request in one prompt. With many files at once, attention is spread thin: one file gets a careful read while a bug in another slips through, and two remarks on one line can contradict each other. A run that sees a single file has nothing else to look at.
            #
            #   Good practice: Review a large change one file per run, with only that file in the prompt, so Claude gives each file its full attention.
            #   Bad practice: Sending a whole large pull request in one prompt and trusting the result: some files get a careful read, others hardly any, and you can't tell which.
            #
            #   So pass_per_file(files) gives each changed file a run of its own, with only that file on stdin, through one_pass(prompt, replay, code).
            # Each file of python_files(FIRST_PUSH) gets its own run, named in the output.
            self.say(f"[1] {file} alone ({SOURCE})")
            # labelled(FIRST_PUSH, file, numbers=True) is that one file with its name and line numbers, so a finding can point at a line.
            code = labelled(FIRST_PUSH, file, numbers=True)
            # prompts/one_file.md keeps the run to problems it can see inside the file, instead of guesses about files it can't see.
            self.one_pass(load_prompt("one_file"), PurePosixPath(file).stem, code)

    def pass_across_files(self, files: list[str]) -> None:
        # Step 2: Add a separate cross-file integration pass that looks only at how the files connect.
        #
        #   Some bugs live between files that each look fine alone. discounts.py returns 10 for a 10% code, cart.py uses that number as a fraction, and only a reader of both sees that a 50-dollar cart then costs minus 450 dollars. No per-file run can see it, because each saw one file.
        #
        #   Good practice: After the per-file passes, add one pass with all the files that looks only for problems between them, and don't show it the earlier findings.
        #   Bad practice: Stopping at per-file passes: a bug that takes two files to see, like a percent in one read as a fraction in the other, is invisible to every run.
        #
        #   So pass_across_files(files) sends all the files together, with a prompt that asks only for problems that need two files to see. It gets no earlier findings, which would draw its eye to the same places: one_pass(prompt, replay, code).
        # This pass is told nothing of the per-file findings; one_pass() drops a finding that repeats one of them, in code.
        self.say("[2] all files together, only how they connect")
        # as_text(FIRST_PUSH, files, numbers=True) puts every file, named and numbered, on stdin, under prompts/across_files.md.
        self.one_pass(load_prompt("across_files"), "across", as_text(FIRST_PUSH, files, numbers=True))

    def verify(self, files: list[str]) -> dict[str, dict]:
        # Step 3: Use a second independent Claude instance to check every finding, without the reviewer's reasoning context.
        #
        #   A reviewer is a poor judge of its own work: in the same session it still remembers why it believed each finding, so it rarely questions one. A fresh session has only the claims and the code, so it reads them as someone else's and tries to disprove them, for example from CLAUDE.md, which says qty is checked before it reaches shop/.
        #
        #   Good practice: Check findings in a fresh claude -p run that gets only the claims and the code, because in the same session Claude remembers its reasons and rarely questions them.
        #   Bad practice: Asking the reviewer to double-check its own findings in the same session (--continue or --resume): it tends to confirm what it already believed.
        #
        #   So verify(files) sends the claims and the code to a new run, which starts a session of its own, and gets a verdict and a confidence back for every id: ask(prompt, schema, replay, stdin, cwd).
        # claims('id', 'file', 'line', 'issue') lists what was found, without the reasoning behind it, after the words of prompts/verify.md.
        prompt = f"{load_prompt('verify')} {self.claims('id', 'file', 'line', 'issue')}"
        # The checker gets the same code, as_text(FIRST_PUSH, files, numbers=True), to test each claim against.
        code = as_text(FIRST_PUSH, files, numbers=True)
        # A plain `claude -p` always starts a new session; only --continue or --resume would carry the earlier reasoning over.
        checked = ask(prompt, load_schema("verdicts"), "multi_pass/verify", stdin=code, cwd=FIRST_PUSH)
        # Its session_id is kept with the others, so the output can show that every run had a session of its own.
        self.sessions.append(checked["session_id"])
        self.say(f"[3] independent check: {len(self.sessions)} runs, {len(set(self.sessions))} different sessions")
        return {v["id"]: v for v in checked["structured_output"]["verdicts"]}


NO_VERDICT = {"verdict": "missing", "confidence": "low", "why": "no verdict returned"}


def route(verdict: dict) -> str:
    # Step 4: Route each finding by the confidence reported alongside it, to enable calibrated review routing.
    #
    #   A verdict is only as useful as the certainty behind it. When the check is sure, code can post the finding or drop it; when it doubts, as with a docstring and code that disagree and nobody knows which is intended, the finding must be neither posted as fact nor lost.
    #
    #   Good practice: Act on a sure verdict only and send anything less sure, or missing, to a person; first check on labelled cases how often Claude's "high" is right.
    #   Bad practice: Posting every finding as fact, or dropping the doubtful ones: a wrong comment costs the team's trust, and a dropped one can hide a real bug.
    #
    #   So route(verdict) turns a verdict and its confidence into "post", "drop" or "ask a person"; main() gives NO_VERDICT to any finding the check left out.
    # Anything below high confidence, NO_VERDICT included, goes to a person instead of being posted or dropped.
    if verdict["confidence"] != "high":
        return "ask a person"
    # A sure "confirmed" is posted as a comment, and a sure "rejected" is dropped.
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
