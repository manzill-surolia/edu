"""
C5.2 · One pass per file, then one pass across the files
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Many files in one request get uneven attention: detailed comments
    on some, shallow ones on others, and two verdicts on the same code.
  - Split the review: first each file alone, for its local problems.
    Then all files together, for what crosses from file to file. The
    exam calls this second part the integration pass.
  - No pass per file can see a broken contract between two files. The
    changed function and its caller must be in the same request.
  - The steps are known before the review starts, so a fixed chain
    fits. An open-ended task needs a plan that changes on the way.

KEY IDEAS
  - What a pass can find depends on what its request holds. Look at the
    requests first, then at the answers.
  - Distractor: "take a model that can read more at once". Wrong: the
    14 files fit already. More room doesn't spread attention evenly.
  - Distractor: "review every file alone and join the comments". Wrong:
    that ends the shallow comments, but nobody follows a value from
    file to file.
  - Distractor: "repeat the full review and keep what most runs agree
    on". Wrong: every run is shallow in the same way, and a bug that
    only one run saw is thrown away.

RUN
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
        # Step 1: The old way: one request with every file and every question. Nothing is cut off, all of it
        # is there. But one answer has to cover 14 files, and it covers them unevenly.
        self.log(f"[1] one request with {len(files)} files")
        return self.ask(ONE_PROMPT, "local-review", {TOGETHER: as_text(files)}).get(TOGETHER, [])

    def local_pass(self, files: dict) -> list[dict]:
        # Step 3: Pass 1: one request per changed file, with that file only and always the same prompt. The
        # last file gets as much attention as the first. The code sets "file": it knows which one it sent.
        requests = {path: as_text({path: rows}) for path, rows in files.items()}
        answers = self.ask(LOCAL_PROMPT, "local-review", requests)
        self.log(f"[3] {len(requests)} requests, one file in each")
        return [{**issue, "file": path} for path, issues in answers.items() for issue in issues]

    def integration_pass(self, files: dict) -> list[dict]:
        if len(files) < 2:
            return []  # one file alone has nothing it could disagree with

        # Step 5: Pass 2: one request with all files again, but with one question: what goes wrong between
        # them? It doesn't get the list of pass 1, which would point it at places that are found already.
        self.log(f"[5] one request with {len(files)} files, one question")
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
