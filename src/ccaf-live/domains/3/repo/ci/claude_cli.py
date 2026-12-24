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
    # Step 1: Run claude with -p (--print) in a pipeline.
    #   Why: nobody is there to write the next message.
    #   - -p runs one prompt, prints the answer and ends.
    #   - Without it, claude starts a session for a person and waits.
    cmd = ["claude", "-p", f"/{name}"]
    cmd += ["--output-format", "json", "--json-schema", (CI / schema).read_text(encoding="utf-8")]  # the text, not the file's name

    # Step 8: Extend Claude Code's system prompt; don't replace it.
    #   Why: its own prompt has the rules for tools and safety a run needs.
    #   - --append-system-prompt(-file) adds text after Claude Code's own.
    #   - --system-prompt(-file) replaces all of it: for a job that is no
    #     coding agent. CLAUDE.md loads with either: it isn't in there.
    cmd += ["--append-system-prompt", IN_CI]
    cmd += [word for file in prompt_files for word in ("--append-system-prompt-file", file)]

    # Nobody can answer a question either. So the run gets one tool,
    # what needs a yes is refused, and turns and money have an end.
    return cmd + ["--tools", "Read", "--permission-mode", "dontAsk", "--max-turns", "20", "--max-budget-usd", "1", "--model", MODEL]


def review_command() -> list[str]:
    # Step 9: Give the review REVIEW.md, the team's rules for reviews.
    #   Why: what to flag and what to skip is for reviews, not every run.
    #   - Code Review and /code-review read REVIEW.md by themselves.
    #   - /review-pr is our own command and doesn't, so append the file.
    return command("review-pr", "findings-schema.json", "REVIEW.md")


def tests_command() -> list[str]:
    return command("missing-tests", "tests-schema.json")


class Job:
    """One job on GitHub, with the repository on its machine. `files` is the code in src/, pull request included."""

    def __init__(self, client, files: dict[str, str]):
        self.client, self.files = client, files
        # Step 6: Start each job on a new machine, with no session to resume.
        #   Why: a review needs fresh eyes on the code.
        #   - The session that wrote the code still has its reasons for each line,
        #     and reads the code with them.
        self.last = None
        self.folder = None  # --live only: a copy of the project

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
