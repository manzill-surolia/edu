"""
The two claude commands of the pipeline, and the machine a job runs on.

  review_command()    the command in .github/workflows/claude-review.yml,
                      with REVIEW.md appended to the system prompt
  tests_command()     the one in .github/workflows/claude-tests.yml,
                      which uses the other one too
  Job(client, files)  one job. `.run(cmd, stdin)` does what
                      `claude ... < request.txt` does in it

  - The workflows write the commands out: a team looks there.
    A test compares both.
  - Without --live, claude_code/print_mode.py runs the command.
  - With --live it is the real claude.
"""

from __future__ import annotations

import sys
from pathlib import Path

from claude_code.files import PROJECT, file_names, in_git
from claude_code.print_mode import Run, ends, start
from claude_env import LIVE, MODEL

CI = Path(__file__).resolve().parent


IN_CI = "This run is in CI, and nobody answers a question. Put the whole answer in the structured output."


def command(name: str, schema: str, *prompt_files: str) -> list[str]:
    # Step 1: Use the -p (or --print) flag for non-interactive mode in automated pipelines, with turn and budget limits.
    #
    #   In CI nobody sits at the keyboard. Without -p, claude starts a session for a person, answers, and waits for the next message until the job's time is up; with -p it runs one prompt, prints the answer and ends, which is what will prevent interactive input hangs. Nobody is there to stop a run that loops either, so the command also sets --max-turns and --max-budget-usd, capping the number of agentic turns and the spend: Claude Code itself stops a run that would otherwise iterate or spend without bound, and Step 7 turns the gate red.
    #
    #   Good practice: run Claude Code in pipelines with -p, and set --max-turns and --max-budget-usd, because nobody is there to answer a question or stop a run that loops.
    #   Bad practice: starting claude without -p in CI: it waits for a message that never comes until the job times out; and a run without limits can keep spending.
    #
    #   So both pipeline commands start with claude -p, ask for JSON by a schema, and end with 20 turns and one dollar at most: command(name, schema, *prompt_files) builds the command that the workflows write out.
    # -p runs the one prompt, here the command /review-pr or /missing-tests, prints the answer and ends.
    cmd = ["claude", "-p", f"/{name}"]
    # --output-format json --json-schema makes the answer data in the schema's form; the schema goes in as its text, not the file's name.
    cmd += ["--output-format", "json", "--json-schema", (CI / schema).read_text(encoding="utf-8")]

    # Step 8: Use --append-system-prompt, extending the default system prompt instead of replacing it.
    #
    #   Claude Code's own system prompt holds its rules for tools and safety, which a coding run needs. Replacing or extending the default system prompt is the choice: --system-prompt and --system-prompt-file replace all of it, which suits only a job that is no coding agent, while --append-system-prompt and --append-system-prompt-file add text after it. CLAUDE.md loads with either, because it isn't in the system prompt: it comes in the conversation.
    #
    #   Good practice: add your instructions with --append-system-prompt, which keeps Claude Code's built-in system prompt and its rules for tools and safety.
    #   Bad practice: using --system-prompt for a coding run: it replaces the whole default prompt, so Claude loses its built-in guidance for tools, edits and safety.
    #
    #   So both commands extend it, with a line that says the run is in CI, and the review also with REVIEW.md: command(name, schema, *prompt_files) adds --append-system-prompt IN_CI, and --append-system-prompt-file for each file.
    # IN_CI says that nobody answers a question, so the whole answer goes into the structured output.
    cmd += ["--append-system-prompt", IN_CI]
    # Each prompt file, such as REVIEW.md for the review, comes after Claude Code's own prompt and before the line for CI.
    cmd += [word for file in prompt_files for word in ("--append-system-prompt-file", file)]

    # Nobody can answer a question either. So the run gets one tool,
    # what needs a yes is refused, and turns and money have an end.
    return cmd + ["--tools", "Read", "--permission-mode", "dontAsk", "--max-turns", "20", "--max-budget-usd", "1", "--model", MODEL]


def review_command() -> list[str]:
    # Step 9: Give the review REVIEW.md, the repository instructions for code review only.
    #
    #   What a review should flag and what it should skip, such as wrong results and lost money but not style and names, is for reviews only, so it isn't in CLAUDE.md, which every run loads. Code Review on GitHub and /code-review read REVIEW.md by themselves; /review-pr is the team's own command and doesn't.
    #
    #   Good practice: keep review-only instructions in a file of their own and pass it only to review runs, because everything in CLAUDE.md loads into every session.
    #   Bad practice: putting what a review should flag into CLAUDE.md: every coding session then carries review rules it doesn't need.
    #
    #   So the review's command appends the file to the system prompt, and the run that writes tests doesn't get it: review_command() calls command("review-pr", "findings-schema.json", "REVIEW.md").
    # REVIEW.md is the third argument, so it goes in with --append-system-prompt-file; tests_command() passes no file.
    return command("review-pr", "findings-schema.json", "REVIEW.md")


def tests_command() -> list[str]:
    return command("missing-tests", "tests-schema.json")


class Job:
    """One job on GitHub, with the repository on its machine. `files` is the code in src/, pull request included."""

    def __init__(self, client, files: dict[str, str]):
        self.client, self.files = client, files
        # Step 6: Use session context isolation: every job is an independent review instance, with no session to resume.
        #
        #   The session that wrote the code still has its reasons for every line, and reads the code with them: in the old pipeline the author's session reviews its own tests with --continue, and finds nothing. A new session has only the code, the diff and the request, so it sees what the code does, not what its author meant.
        #
        #   Good practice: review code in a new session, not the one that wrote it, because the author's session reads the code through its own reasons for each line.
        #   Bad practice: reviewing with --continue in the session that wrote the code: as in the old pipeline here, it sees what it meant to write and finds nothing.
        #
        #   So every job runs on a new machine, and nothing is carried over from another job: Job(client, files) starts with no session to resume, so a --continue would find none.
        # self.last is the session that a --continue would take up; a new job has none.
        self.last = None
        # --live only: a copy of the project, made at the first real run.
        self.folder = None

    def run(self, cmd: list[str], stdin: str = "") -> Run:
        if LIVE and ends(cmd):
            return self.run_real_claude(cmd, stdin)
        run = start(self.client, cmd, stdin, in_git(), self.files, self.last)
        self.last = run.session or self.last
        return run

    def run_real_claude(self, cmd: list[str], stdin: str) -> Run:
        import shutil
        import subprocess
        import tempfile

        exe = shutil.which(cmd[0])
        if not exe:
            sys.exit("--live needs Claude Code on this computer: https://code.claude.com/docs/en/setup")
        if exe.lower().endswith((".cmd", ".bat")):  # npm on Windows: cmd.exe would break the quotes in the schema
            sys.exit("--live needs the native Windows install of Claude Code, not npm's claude.cmd: "
                     "https://code.claude.com/docs/en/setup")
        self.folder = self.folder or tempfile.TemporaryDirectory(prefix="quillgate-")  # deleted when the program ends
        for name, text in ({n: (PROJECT / n).read_bytes() for n in file_names()} | {p: t.encode() for p, t in self.files.items()}).items():
            target = Path(self.folder.name) / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text)
        try:
            done = subprocess.run([exe, *cmd[1:]], input=stdin, cwd=self.folder.name, timeout=900,
                                  capture_output=True, text=True, encoding="utf-8")
        except subprocess.TimeoutExpired:  # stopped after 15 minutes, as on GitHub: no output, so data_of() finds no result
            return Run("", 1)
        if not done.stdout.strip():
            print(done.stderr.strip()[:300], file=sys.stderr)
        return Run(done.stdout, done.returncode)
