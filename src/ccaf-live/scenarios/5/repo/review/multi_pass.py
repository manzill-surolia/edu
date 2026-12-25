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

    # pass_per_file(): reviews each file in a run of its own, with only that file in the prompt, and adds the new findings to self.findings.
    #   def pass_per_file(...)  makes a method with this name; main()
    #                           runs it
    #   self                    the Review object: the findings so far
    #   files: list[str]        input: the shop's files, ["shop/cart.py",
    #                           "shop/discounts.py", "shop/payments.py"]
    #   -> None                 returns nothing: it adds to self.findings
    def pass_per_file(self, files: list[str]) -> None:
        # We go through the files one by one.
        for file in files:
            #   Good practice: Review a large change one file per run, with only that file in the prompt, so the model gives each file its full attention.

            #   Bad practice: Sending a whole large pull request in one prompt and trusting the result: some files get a careful read, others hardly any, and you can't tell which.

            # Step 1:

            # We print which file is reviewed alone, and SOURCE: "claude -p" or "saved reply".
            self.say(f"[1] {file} alone ({SOURCE})")

            # labelled(FIRST_PUSH, file, numbers=True) is that one file with its name and line numbers, so a finding can point at a line.
            code = labelled(FIRST_PUSH, file, numbers=True)

            # one_pass() sends prompts/one_file.md, which keeps the run to problems it can see inside the file; the file's stem (cart for shop/cart.py) names the saved reply.
            #   load_prompt("one_file")   the text of prompts/one_file.md
            #   PurePosixPath(file).stem  the name without .py: "cart"
            #   code                      the file, numbered, on stdin
            self.one_pass(load_prompt("one_file"), PurePosixPath(file).stem, code)

    #   Good practice: After the per-file passes, add one pass with all the files that looks only for problems between them, and don't show it the earlier findings.

    #   Bad practice: Stopping at per-file passes: a bug that takes two files to see, like a percent in one read as a fraction in the other, is invisible to every run.

    # pass_across_files(): reviews all the files together in one run that looks only for problems between them, and adds its new findings.
    #   def pass_across_files(...)  makes a method with this name; main()
    #                               runs it
    #   self                        the Review object: the findings so far
    #   files: list[str]            input: the shop's files,
    #                               ["shop/cart.py", ...]
    #   -> None                     returns nothing: it adds the findings
    def pass_across_files(self, files: list[str]) -> None:
        # Step 2:

        # We print the heading of step 2.
        self.say("[2] all files together, only how they connect")

        # one_pass() sends prompts/across_files.md, with every file, named and numbered by as_text(FIRST_PUSH, files, numbers=True), on stdin.
        #   load_prompt("across_files")  the text of prompts/across_files.md
        #   "across"                     names the saved reply
        #   as_text(FIRST_PUSH, ...)     the files, numbered, as one text
        self.one_pass(load_prompt("across_files"), "across", as_text(FIRST_PUSH, files, numbers=True))

    #   Good practice: Check findings in a fresh claude -p run that gets only the claims and the code, because in the same session the model remembers its reasons and rarely questions them.

    #   Bad practice: Asking the reviewer to double-check its own findings in the same session (--continue or --resume): it tends to confirm what it already believed.

    # verify(): has a fresh run check every finding against the code, and returns the verdicts by finding id.
    #   def verify(...)     makes a method with this name; main() runs it
    #   self                the Review object: the findings to check
    #   files: list[str]    input: the shop's files, ["shop/cart.py", ...]
    #   -> dict[str, dict]  returns each verdict under its finding's id:
    #                       {"R1": {"verdict": "rejected", ...}, ...}
    def verify(self, files: list[str]) -> dict[str, dict]:
        # Step 3:

        # The prompt is prompts/verify.md followed by the claims: each finding's id, file, line and issue, as JSON from self.claims().
        #   load_prompt('verify')   the text of prompts/verify.md
        #   self.claims('id', ...)  the findings, 4 fields each, as JSON
        #   f"{...} {...}"          the two texts, a space between
        prompt = f"{load_prompt('verify')} {self.claims('id', 'file', 'line', 'issue')}"

        # The checker gets the same code, as_text(FIRST_PUSH, files, numbers=True), to test each claim against.
        code = as_text(FIRST_PUSH, files, numbers=True)

        # ask() runs a plain `claude -p`, which always starts a new session; only --continue or --resume would carry the earlier reasoning over.
        checked = ask(prompt, load_schema("verdicts"), "multi_pass/verify", stdin=code, cwd=FIRST_PUSH)

        # Its session_id is kept with the others, so the output can show that every run had a session of its own.
        self.sessions.append(checked["session_id"])

        # len() counts the runs so far: one session_id was kept for each.
        run_count = len(self.sessions)

        # set() keeps each session_id once, so len() of it counts the different sessions.
        session_count = len(set(self.sessions))

        # We print how many runs there were and how many different sessions: "5 runs, 5 different sessions".
        self.say(f"[3] independent check: {run_count} runs, {session_count} different sessions")

        # We return each verdict under its finding's id (the braces are a short for loop that builds a dict).
        #   checked["structured_output"]  the checker's answer, as data
        #   ["verdicts"]                  its list of verdicts
        #   {v["id"]: v for v in ...}     a dict: "R1" -> its verdict
        return {v["id"]: v for v in checked["structured_output"]["verdicts"]}


NO_VERDICT = {"verdict": "missing", "confidence": "low", "why": "no verdict returned"}


#   Good practice: Act on a sure verdict only and send anything less sure, or missing, to a person; first check on labelled cases how often the model's "high" is right.

#   Bad practice: Posting every finding as fact, or dropping the doubtful ones: a wrong comment costs the team's trust, and a dropped one can hide a real bug.

# route(): decides what happens to one finding from its verdict: post it, drop it, or ask a person.
#   def route(...)  makes a function with this name; main() runs it
#   verdict: dict   input: the checker's verdict on one finding:
#                   {"verdict": "confirmed", "confidence": "high", ...}
#   -> str          returns what to do: "post", "drop" or "ask a person"
def route(verdict: dict) -> str:
    # Step 4:

    # If the checker is not sure (its confidence is not "high"), a person decides, so we return "ask a person".
    if verdict["confidence"] != "high":
        return "ask a person"

    # A sure "confirmed" is posted as a comment, and a sure "rejected" is dropped: we look the verdict up in a small dict.
    #   {"confirmed": "post", ...}  each sure verdict with what to do
    #   [verdict["verdict"]]        the one for this verdict: "post"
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
