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

    #   Good practice: Split a large review into smaller requests instead of asking for one answer over many files: attention thins out in the middle of a long input.

    #   Bad practice: Sending all 14 files in one request, as one_pass() does with ONE_PROMPT, gives the middle files vague remarks like "Consider more error handling".

    # one_pass(): the old way, one request that holds every file of the pull request; it returns the issues found.
    #   def one_pass(...)  makes a method with this name; main() runs it
    #   self               the Reviewer that sends the requests
    #   files: dict        input: every changed file and its rows:
    #                      "stock/receiving.py" -> [(10, "+", ...)]
    #   -> list[dict]      returns the issues, or [] when the run failed
    def one_pass(self, files: dict) -> list[dict]:
        # Step 1:

        # We log that one request goes out, with the number of files in it.
        self.log(f"[1] one request with {len(files)} files")

        # as_text() puts every file in one text, with a "=== path" line above each one.
        all_files_text = as_text(files)

        # requests holds that one request, under the name TOGETHER ("all files together").
        requests = {TOGETHER: all_files_text}

        # ask(prompt, schema, requests) sends it once with ONE_PROMPT and gives back the issues of each run that finished.
        answers = self.ask(ONE_PROMPT, "local-review", requests)

        # get() gives the issues of that one request, or [] when its run did not finish.
        return answers.get(TOGETHER, [])

    #   Good practice: Review each file in a request of its own, with the same prompt, so the last file gets the attention of the first and equal code gets equal verdicts.

    #   Bad practice: Packing every file into one request lets the verdict on a line depend on where its file stands in the list.

    # local_pass(): pass 1, one request per changed file, all with LOCAL_PROMPT; it returns the issues of every file in one list.
    #   def local_pass(...)  makes a method with this name; main() runs it
    #   self                 the Reviewer that sends the requests
    #   files: dict          input: every changed file and its rows:
    #                        "stock/receiving.py" -> [(10, "+", ...)]
    #   -> list[dict]        returns the issues, each with its "file"
    def local_pass(self, files: dict) -> list[dict]:
        # Step 3:

        # We make one request per file: its path -> the text of that file alone, by as_text().
        #   {... for path, rows in ...}  a short for loop that makes a dict
        #   as_text({path: rows})        the text of this one file
        requests = {path: as_text({path: rows}) for path, rows in files.items()}

        # ask(prompt, schema, requests) runs one claude -p per request and keeps the answers of the runs that finished, path -> issues.
        answers = self.ask(LOCAL_PROMPT, "local-review", requests)

        # We log how many requests went out, one file in each.
        self.log(f"[3] {len(requests)} requests, one file in each")

        # all_issues starts as an empty list; it will hold the issues of every file, in the order of the files.
        all_issues = []

        # We go through the answers: each file's path and the issues found in it.
        for path, issues in answers.items():
            # We go through the issues of that file, one at a time.
            for issue in issues:
                # We append a copy with "file" set by us (`**issue` copies its keys): the code knows which file it sent, so the model can't name the wrong one.
                all_issues.append({**issue, "file": path})

        # We return the issues of all the files in one list.
        return all_issues

    # integration_pass(): pass 2, one request with all the files and one question, what breaks between them; it returns the issues.
    #   def integration_pass(...)  makes a method with this name; main()
    #                              runs it after local_pass()
    #   self                       the Reviewer that sends the requests
    #   files: dict                input: every changed file and its rows
    #   -> list[dict]              returns the issues, each with "from"
    #                              and "to": stock/reservations.py:19 ->
    #                              stock/orders.py:11
    def integration_pass(self, files: dict) -> list[dict]:
        # One file alone has nothing it could disagree with, so with fewer than two files we return an empty list.
        if len(files) < 2:
            return []

        #   Good practice: Give the cross-file pass all the files and one question, what breaks between them, and not pass 1's list, which would steer it to known places.

        #   Bad practice: Relying on per-file passes alone: no request holds both reservations.py and orders.py, so the broken contract between them is never seen.

        # Step 5:

        # We log that one request goes out, with all the files and one question.
        self.log(f"[5] one request with {len(files)} files, one question")

        # as_text() puts every file in one text, with a "=== path" line above each one.
        all_files_text = as_text(files)

        # requests holds that one request, under the name TOGETHER ("all files together").
        requests = {TOGETHER: all_files_text}

        # ask(prompt, schema, requests) sends it with INTEGRATION_PROMPT; a run that didn't finish is kept in self.failed.
        answers = self.ask(INTEGRATION_PROMPT, "integration-review", requests)

        # get() gives the issues of that one request, or [] when its run did not finish.
        return answers.get(TOGETHER, [])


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
