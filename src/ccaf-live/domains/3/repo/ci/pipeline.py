"""
A run in CI: it ends, returns data, and knows only what you send.

Runs the review and the test jobs, first as before, then as now.
  - The jobs before each have one mistake (ci/old_jobs.py).
  - Now: -p, a JSON schema, a request with what came before,
    and REVIEW.md after Claude Code's own system prompt.

Run:
  python -m ci.pipeline          scripted replies, no key
  python -m ci.pipeline --live   eight runs of the real claude -p, on a
                                 copy of this project
"""

from __future__ import annotations

import sys
import textwrap

from backend.github import PullRequest
from backend.store import standards_for
from ci import old_jobs
from ci.claude_cli import IN_CI, Job, review_command, tests_command
from ci.request import functions_of, review_request, tests_in, tests_request
from ci.result import NoResult, add_tests, by_status, data_of, gate, github_review
from claude_code.files import in_git
from claude_code.print_mode import options_of, system_prompt
from claude_code.session import Session
from memory.who_gets_what import missing


def post(pull_request: PullRequest, stdout: str) -> dict:
    """The step after the run: the findings become comments. Returns the data of the run."""
    data = data_of(stdout)
    pull_request.review(github_review(data, pull_request.diff(), pull_request.comments))
    return data


def on_one_line(comments: list[dict]) -> int:
    """How many lines of the code have more than one comment now."""
    places = [(c["path"], c["line"]) for c in comments if c["line"]]
    return sum(places.count(place) > 1 for place in set(places))


def done_before(tests: list[dict], code: str, test_code: str) -> list[str]:
    """The new tests that do the same as one that exists. It compares the calls word for word, so it finds the plain copies."""
    functions = functions_of(code)
    there = [t["does"] for t in tests_in(test_code, functions)]
    return [t["name"] for new in tests for t in tests_in(new["code"], functions) if t["does"] in there]


def in_context(disk: dict[str, str], path: str) -> str:
    """How many of the team's standards for this file a run has, once Claude has opened it."""
    session, everything = Session(disk), len(standards_for(path))
    session.open_file(path)
    return f"{everything - len(missing(session, path))} of {everything}"


def prompt_of(cmd: list[str]) -> str:
    """What the system prompt of a run is made of: Claude Code's own, or only the text that replaced it."""
    from commands.run_a_command import SYSTEM

    given, disk = options_of(cmd), in_git()
    text = system_prompt(given, disk)
    parts = [("Claude Code's own", SYSTEM), ("the line for CI", IN_CI), ("REVIEW.md", disk["REVIEW.md"]),
             ("your own text", given.get("--system-prompt") or "\0")]
    there = sorted((text.index(part), name) for name, part in parts if part in text)
    return ", then ".join(name for _, name in there) + ("" if SYSTEM in text else ". Claude Code's own: gone")


def review_rules(cmd: list[str]) -> str:
    """The sections of REVIEW.md that are in the system prompt of a run."""
    rules = in_git()["REVIEW.md"]
    if rules not in system_prompt(options_of(cmd), in_git()):
        return "none of it"
    return ", ".join(line[3:] for line in rules.splitlines() if line.startswith("## "))


def main() -> None:
    from claude_code.tools import copy_of_the_shop
    from claude_env import ScriptedClient
    from commands.run_a_command import size
    from demo.payment_pull_request import FIRST_PUSH, HANDLER, SECOND_PUSH, TESTS
    from demo.payment_review import SCRIPT
    from explain import explained

    say = explained({
        1: "Without -p, claude waits for the next message. With it, claude prints the answer and ends.",
        2: "The schema gives every finding a file, a line and a severity. So a script can post it.",
        3: "CLAUDE.md and the rules load in a pipeline too. --bare leaves them out.",
        4: "A new run doesn't know what the last one found. The request has to say it.",
        5: "A path says that tests exist, not which cases they cover. The request lists them.",
        6: "The author's session still has its reasons for the code. A new session has only the code.",
        7: "A run that stopped early has no findings either. First ask whether it is a result.",
        8: "Appending keeps Claude Code's prompt, with its rules for tools and safety. Replacing drops all of it.",
        9: "REVIEW.md is for reviews only. Code Review reads it; our /review-pr gets it appended.",
    })
    client = ScriptedClient(SCRIPT)  # with --live, a job starts the real claude and doesn't use it
    shop, name = copy_of_the_shop(), HANDLER.rpartition("/")[2]

    def list_of(findings: list[dict]) -> None:
        for f in findings:
            first_sentence = f["finding"].partition(". ")[0].rstrip(".")
            print(f"      line {f['line']:<3} {f['severity']}: {textwrap.shorten(first_sentence, 80, placeholder=' ...')}")

    def reviewed(run) -> None:
        if run.session:  # with --live, nobody outside can see what a session holds
            print(f"      the author's work in its context: {size(run.before):,} characters")
        findings = data_of(run.stdout)["findings"]
        print(f"      findings: {len(findings)}")
        list_of(findings)

    print("BEFORE: the pipeline, with five mistakes\n")
    run = Job(client, shop).run(old_jobs.command_without_print())
    say('[1] claude "Review this pull request."')
    print("      it answers, then waits for a person until time is up" if run.exit_code is None else "      it ended")

    pull_request = PullRequest(shop)
    pull_request.push(FIRST_PUSH)
    first = Job(client, pull_request.files).run(review_command(), review_request(pull_request.diff(), []))
    post(pull_request, first.stdout)
    before = len(pull_request.comments)
    pull_request.push(SECOND_PUSH)
    again = Job(client, pull_request.files).run(review_command(), old_jobs.request_without_findings(pull_request.diff()))
    post(pull_request, again.stdout)
    say("\n[4] The second push. The request: only the diff")
    print(f"      comments: {before}, then {len(pull_request.comments)}. Lines with two of them: {on_one_line(pull_request.comments)}")

    files = pull_request.files
    author = Job(client, files)
    tests = data_of(author.run(tests_command(), old_jobs.request_with_paths(HANDLER, TESTS)).stdout)["tests"]
    say("\n[5] New tests. The request: the paths of two files")
    print(f"      new tests: {len(tests)}. Copies of one that exists: {len(done_before(tests, files[HANDLER], files[TESTS]))}")

    with_tests = PullRequest(files)
    with_tests.push({TESTS: add_tests(files[TESTS], tests)})
    author.files = with_tests.files
    run = author.run(old_jobs.review_in_the_same_session(), review_request(with_tests.diff(), []))
    say('\n[6] The author reviews them: claude -p ... --continue')
    reviewed(run)

    say('\n[8] The review: --system-prompt "You review ..."')
    print(f"      its system prompt: {prompt_of(old_jobs.review_with_its_own_prompt())}")
    print("      CLAUDE.md still loads: it comes in the conversation")

    print("\nAFTER: the same pipeline, repaired\n")
    say('[1] claude -p "/review-pr" < request.txt')
    print(f"      it ended. Exit code {first.exit_code}")
    pull_request = PullRequest(shop)
    pull_request.push(FIRST_PUSH)
    data = post(pull_request, first.stdout)
    say("[2] --output-format json --json-schema ...\n      comments on the pull request:")
    list_of(data["findings"])
    say(f"[3] the standards for {name} in its context:\n"
        f"      {in_context(in_git(), HANDLER)}. With --bare: {in_context({}, HANDLER)}")

    pull_request.push(SECOND_PUSH)
    comments = list(pull_request.comments)
    second = Job(client, pull_request.files).run(review_command(), review_request(pull_request.diff(), comments))
    data = post(pull_request, second.stdout)
    still_open, fixed = by_status(data, comments)
    say(f"\n[4] The second push. The request: diff and {len(comments)} findings")
    print(f"      fixed: {len(fixed)}. Still open: {len(still_open)}. New: {len(data['findings'])}")
    print(f"      comments: {len(comments)}, then {len(pull_request.comments)}. Lines with two of them: {on_one_line(pull_request.comments)}")
    list_of(data["findings"])

    tests = data_of(Job(client, files).run(tests_command(), tests_request(HANDLER, TESTS, files)).stdout)["tests"]
    say(f"\n[5] New tests. The request: the {len(tests_in(files[TESTS], functions_of(files[HANDLER])))} tests that exist, too")
    print(f"      new tests: {len(tests)}. Copies of one that exists: {len(done_before(tests, files[HANDLER], files[TESTS]))}")
    for test in tests:
        print(f"      {test['name']}")

    with_tests = PullRequest(files)
    with_tests.push({TESTS: add_tests(files[TESTS], tests)})
    run = Job(client, with_tests.files).run(review_command(), review_request(with_tests.diff(), []))
    say('\n[6] A new session reviews them, in another job')
    reviewed(run)

    short = review_command()
    short[short.index("--max-turns") + 1] = "1"
    stopped = Job(client, pull_request.files).run(short, review_request(pull_request.diff(), comments))
    words = {0: "green", 1: "red, a serious finding is open", 2: "red, there is no result"}
    say(f"\n[7] The gate of the pull request\n      its last review: {words[gate(second.stdout, comments)]}")
    print(f"      a run that stops after 1 turn: {words[gate(stopped.stdout, comments)]}")
    print(f"      a gate that only counts findings: {words[old_jobs.gate_that_counts(stopped.stdout)]}")

    say(f'\n[8] --append-system-prompt "{IN_CI.partition(",")[0]} ..."')
    print(f"      the review's system prompt: {prompt_of(review_command())}")
    print(f"      the system prompt of the tests: {prompt_of(tests_command())}")
    say("\n[9] --append-system-prompt-file REVIEW.md")
    print(f"      in the review's system prompt: {review_rules(review_command())}")
    print(f"      in the prompt of the run that writes tests: {review_rules(tests_command())}")


if __name__ == "__main__":
    try:
        main()
    except NoResult as problem:
        sys.exit(f"A run gave no result: {problem}. Start the program again.")
