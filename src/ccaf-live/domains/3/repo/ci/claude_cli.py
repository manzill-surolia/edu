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


#   Good practice: run Claude Code in pipelines with -p, and set --max-turns and --max-budget-usd, because nobody is there to answer a question or stop a run that loops.

#   Bad practice: starting claude without -p in CI: it waits for a message that never comes until the job times out; and a run without limits can keep spending.

# We define command(): it builds one claude command line for the pipeline, as a list of words (-> list[str]), from a command's name, a schema file and any prompt files.
def command(name: str, schema: str, *prompt_files: str) -> list[str]:
    # Step 1:

    # We start the list with claude, -p (print mode: one answer, then it ends) and the slash command, such as /review-pr, made with an f-string.
    cmd = ["claude", "-p", f"/{name}"]

    # We add --output-format json and --json-schema, so the answer is data in the schema's form; the schema goes in as its text (read_text), not the file's name.
    cmd += ["--output-format", "json", "--json-schema", (CI / schema).read_text(encoding="utf-8")]

    #   Good practice: add your instructions with --append-system-prompt, which keeps Claude Code's built-in system prompt and its rules for tools and safety.

    #   Bad practice: using --system-prompt for a coding run: it replaces the whole default prompt, so the model loses its built-in guidance for tools, edits and safety.

    # Step 8:

    # We add IN_CI with --append-system-prompt: the line that says nobody answers in CI goes after Claude Code's own system prompt, which stays.
    cmd += ["--append-system-prompt", IN_CI]

    # For each prompt file, such as REVIEW.md, we add --append-system-prompt-file and its name; it comes after Claude Code's own prompt and before the line for CI (the brackets are a short for loop).
    cmd += [word for file in prompt_files for word in ("--append-system-prompt-file", file)]

    # Nobody can answer a question either, so we return cmd with one tool (Read), dontAsk (what needs a yes is refused), at most 20 turns, at most 1 dollar, and the model MODEL.
    return cmd + ["--tools", "Read", "--permission-mode", "dontAsk", "--max-turns", "20", "--max-budget-usd", "1", "--model", MODEL]


#   Good practice: keep review-only instructions in a file of their own and pass it only to review runs, because everything in CLAUDE.md loads into every session.

#   Bad practice: putting what a review should flag into CLAUDE.md: every coding session then carries review rules it doesn't need.

# We define review_command(): it gives the command line of the review run, as a list of words (-> list[str]).
def review_command() -> list[str]:
    # Step 9:

    # We call command() with /review-pr, the findings schema and REVIEW.md, so only the review run gets REVIEW.md appended to its system prompt.
    return command("review-pr", "findings-schema.json", "REVIEW.md")


def tests_command() -> list[str]:
    return command("missing-tests", "tests-schema.json")


class Job:
    """One job on GitHub, with the repository on its machine. `files` is the code in src/, pull request included."""

    # We define __init__(): it sets up one job with the client (the connection to the model) and the shop's code in src/ (files).
    def __init__(self, client, files: dict[str, str]):
        # We keep the client and the files on the job (self).
        self.client, self.files = client, files

        #   Good practice: review code in a new session, not the one that wrote it, because the author's session reads the code through its own reasons for each line.

        #   Bad practice: reviewing with --continue in the session that wrote the code: as in the old pipeline here, it sees what it meant to write and finds nothing.

        # Step 6:

        # A new job starts with no earlier session (self.last is None), so a run on it can't continue the one that wrote the code.
        self.last = None

        # self.folder is used with --live only: a copy of the project, made at the first real run; until then it is None.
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
