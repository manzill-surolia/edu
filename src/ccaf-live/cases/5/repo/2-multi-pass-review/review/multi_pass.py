"""
One pass per file, then one pass across the files.

A big pull request in one request gets an uneven review.
  - Pass 1 sends each changed file alone, always with the same prompt.
  - Pass 2 sends all files with one question: what breaks between them?
  - Code merges both lists into one comment.

Run:
  python -m review.multi_pass          scripted replies, no key
  python -m review.multi_pass --live   16 real `claude -p` runs
"""

from __future__ import annotations

from claude_env import LIVE
from review.command import build_command, why_unfinished
from review.diff import as_text
from review.prompts import INTEGRATION_PROMPT, LOCAL_PROMPT, ONE_PROMPT

TOGETHER = "all files together"  # the name of a request that holds every file


def quiet(line: str) -> None:
    """The default log: say nothing."""


def each(work, texts: list[str]) -> list:
    """The passes don't need each other's answers, so real ones run four at a time."""
    if not LIVE:
        return [work(text) for text in texts]
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(work, texts))


class Reviewer:
    """Sends the requests of a review. `claude` runs one command: the real one, or the stand-in of demo/."""

    def __init__(self, claude, log=quiet):
        self.claude, self.log = claude, log
        self.sent: dict[str, str] = {}  # what each request held, so that a run or a test can look
        self.failed: dict[str, str] = {}  # what nobody has reviewed, and why

    def ask(self, prompt: str, schema: str, requests: dict[str, str]) -> dict[str, list[dict]]:
        """One claude run for each request. Returns the issues of those that finished; the others are in self.failed."""
        self.sent |= requests
        command, answers = build_command(prompt, schema), {}
        for name, envelope in zip(requests, each(lambda text: self.claude(command, text), list(requests.values()))):
            if why := why_unfinished(envelope):
                self.failed[name] = why
            else:
                answers[name] = envelope["structured_output"]["issues"]
        return answers

    def answered(self) -> list[str]:
        """The text of every request whose run finished."""
        return [text for name, text in self.sent.items() if name not in self.failed]

    def one_pass(self, files: dict) -> list[dict]:
        # Step 1: Identify attention degradation in single-pass reviews: the old job sends every file in one request.
        #
        #   Nothing is cut off in the old job: all 14 files of the pull request and every question are in the request. But one answer has to cover all of them, and its attention runs thin in the middle ("lost in the middle"): in this scripted run the first files get real bugs, files 6 to 10 mostly remarks like "Consider more error handling".
        #
        #   Good practice: Split a large review into smaller requests instead of asking for one answer over many files: attention thins out in the middle of a long input.
        #   Bad practice: Sending all 14 files in one request, as one_pass() does with ONE_PROMPT, gives the middle files vague remarks like "Consider more error handling".
        #
        #   So the run starts with the old job, to show the problem before the fix: one request with ONE_PROMPT and all files, in one_pass(files).
        # The log line says how many files share this one request.
        self.log(f"[1] one request with {len(files)} files")
        # as_text(files) puts every file in one text under the name TOGETHER, and ask(prompt, schema, requests) sends it once.
        return self.ask(ONE_PROMPT, "local-review", {TOGETHER: as_text(files)}).get(TOGETHER, [])

    def local_pass(self, files: dict) -> list[dict]:
        # Step 3: Phase 1 (local): review each changed file for local issues only, in a request of its own.
        #
        #   A request that holds one file has nothing else to share its attention with, so file 14 is read as closely as file 1. Every file also gets the very same prompt in a new session, so the same code is judged by the same rules wherever it stands: in this scripted run the same line in receiving.py and returns.py is reported in both files.
        #
        #   Good practice: Review each file in a request of its own, with the same prompt, so the last file gets the attention of the first and equal code gets equal verdicts.
        #   Bad practice: Packing every file into one request lets the verdict on a line depend on where its file stands in the list.
        #
        #   So pass 1 makes one request per changed file, all with LOCAL_PROMPT and the local-review schema, in local_pass(files).
        # One request per file: as_text({path: rows}) holds that file only.
        requests = {path: as_text({path: rows}) for path, rows in files.items()}
        # ask(prompt, schema, requests) runs one claude -p per request and keeps the answers of the runs that finished.
        answers = self.ask(LOCAL_PROMPT, "local-review", requests)
        self.log(f"[3] {len(requests)} requests, one file in each")
        # The code sets "file" itself: it knows which file it sent, so Claude can't name the wrong one.
        return [{**issue, "file": path} for path, issues in answers.items() for issue in issues]

    def integration_pass(self, files: dict) -> list[dict]:
        if len(files) < 2:
            return []  # one file alone has nothing it could disagree with

        # Step 5: Phase 2 (integration): send all files with 1 prompt analyzing cross-file impacts.
        #
        #   Some bugs live between two files: reserve() in reservations.py now returns False, but place() in orders.py still waits for OutOfStock, so an order is confirmed without stock. Pass 1 can never see that, because no request of it holds both files. This pass needs all files at once, but it has one question only: what goes wrong between them?
        #
        #   Good practice: Give the cross-file pass all the files and one question, what breaks between them, and not pass 1's list, which would steer it to known places.
        #   Bad practice: Relying on per-file passes alone: no request holds both reservations.py and orders.py, so the broken contract between them is never seen.
        #
        #   So pass 2 is one request with every file, INTEGRATION_PROMPT and the integration-review schema, in integration_pass(files).
        # It doesn't get the list of pass 1: that list would point it at places that are found already.
        self.log(f"[5] one request with {len(files)} files, one question")
        # ask(prompt, schema, requests) sends the one request; a run that didn't finish gives no issues and is kept in self.failed.
        return self.ask(INTEGRATION_PROMPT, "integration-review", {TOGETHER: as_text(files)}).get(TOGETHER, [])


def main() -> None:
    from demo.stand_in import stand_in
    from evals.score import BUGS, DIFF, name, verdict
    from explain import explained
    from review.command import run_claude
    from review.diff import changed_files
    from review.merge import comment, disagreements, merge

    say = explained({
        1: "Every file is in the request, so nothing is cut off. But one answer has to cover all of them.",
        2: "Code looks for a reported line in the other files. The same code should get the same verdict.",
        3: "Pass 1: a new session for each file, with the same prompt. No file has to share the attention.",
        4: "A pass that failed found nothing either. Name it, or its file looks clean.",
        5: "Pass 2 needs all files at once, but it has one question: what goes wrong between them?",
        6: "Code joins both lists, tags each issue with its pass and drops what is there twice.",
        7: "Look at the requests first: no pass can find a bug whose two files it never got together.",
    })
    files = changed_files(DIFF)
    number = {path: n for n, path in enumerate(files, 1)}
    claude = run_claude if LIVE else stand_in
    where = lambda at: f"{at['file'].removeprefix('stock/')}:{at['line']}"

    print("BEFORE: one pass over the whole pull request")
    old = Reviewer(claude, say)
    before = merge(old.one_pass(files), [], files)
    if old.failed:
        raise SystemExit(f"The review did not finish ({old.failed[TOGETHER]}). Fix this first, then run it again.")
    for issue in sorted(before["local"], key=lambda one: number.get(one["file"], 0)):
        print(f"  file {number.get(issue['file'], '?'):>2} {where(issue):<18}{issue['explanation']}")
    two_verdicts = disagreements(before, files)
    for issue, (path, line) in two_verdicts:
        say(f"[2] {where(issue)} is reported, the same line\n    in {where({'file': path, 'line': line})} (file {number[path]}) is not")
    if not two_verdicts:
        say("[2] no reported line stands in another file too")

    print("\nAFTER: a pass per file, then a pass across the files")
    new = Reviewer(claude, say)
    local = new.local_pass(files)
    pass_1 = new.answered()
    with_issue = {issue["file"] for issue in local}
    print(f"    issues in {len(with_issue)} files, nothing in {len(files) - len(with_issue) - len(new.failed)}")
    say(f"[4] {len(files) - len(new.failed)} of {len(files)} files were reviewed")
    across = new.integration_pass(files)
    print(f"    {len(across)} issues")
    review = merge(local, across, files)
    say(f"[6] {len(local)} + {len(across)} issues, {len(review['dropped'])} dropped as a repeat. The comment:")
    text = comment(review, disagreements(review, files), new.failed)
    print("\n".join(f"  {line}" for line in text.splitlines() if line))

    say(f"[7] {'the bug is in':<20}before  pass 1    both")
    for bug in BUGS:
        cells = [verdict(bug, old.answered(), before["local"]), verdict(bug, pass_1, review["local"]),
                 verdict(bug, new.answered(), review["local"] + review["integration"])]
        print(f"  {name(bug):<22}{cells[0]:<8}{cells[1]:<10}{cells[2]}")
    if not LIVE:
        print("\nScripted replies (demo/stand_in.py): they show what\neach request held, not how well Claude reviews.")


if __name__ == "__main__":
    main()
