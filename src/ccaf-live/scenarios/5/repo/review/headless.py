"""
Review a pull request with `claude -p` and a JSON schema.

The review comes back as data, so a script can read and post it.
  - runner/claude_cli.py starts the command, or reads a saved reply.
  - The prompt is prompts/review_diff.md; the shape schemas/findings.json.

Run:
  python -m review.headless          saved replies, no key needed
  python -m review.headless --live   runs the real `claude` command
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from claude_env import LIVE, MODEL
from explain import explained
from review.sources import FIRST_PUSH
from runner.claude_cli import REVIEW_RULES, ROOT, SOURCE, load_prompt, load_rules, load_schema, note, run


#   Good practice: Run Claude Code in CI with -p, a fixed tool list, a permission mode that never asks (dontAsk), and --max-turns and --max-budget-usd caps.

#   Bad practice: Starting Claude Code in CI without -p, or without the caps: it waits for input nobody will type, and a run that goes in circles keeps spending.

# We define build_command(): it builds one claude -p command as a list of words (-> list[str]); dontAsk turns down what needs a person's yes, and --max-turns and --max-budget-usd stop runs in circles.
def build_command(prompt: str, schema: dict, tools: str = "", max_turns: int = 5, max_usd: float = 1,
                  review_rules: bool = False) -> list[str]:
    # Step 2:

    # We return -p, the prompt, JSON in the schema's shape (json.dumps), --tools, dontAsk, both caps, --model, --strict-mcp-config (no MCP servers from settings files), and REVIEW.md if review_rules.
    return ["claude", "-p", prompt,
            "--output-format", "json", "--json-schema", json.dumps(schema),
            "--tools", tools, "--permission-mode", "dontAsk",
            "--max-turns", str(max_turns), "--max-budget-usd", str(max_usd),
            "--model", MODEL, "--strict-mcp-config",
            *(["--append-system-prompt", load_rules()] if review_rules else [])]


#   Good practice: Pass a JSON schema (--output-format json with --json-schema) whenever a script, not a person, reads the model's answer, so every run has the same fields.

#   Bad practice: Asking for the review in plain words and parsing the text: each run words it differently, so the script breaks the first time the wording changes.

# We define review_command(): it builds the command for a whole pull request, which may look things up in the checkout but change nothing (-> list[str]).
def review_command() -> list[str]:
    # Step 1:

    # load_schema("findings") reads schemas/findings.json, the shape every finding must have.
    schema = load_schema("findings")

    # We return build_command() with load_prompt("review_diff"), the prompt without its notes; the run may look things up (Read,Grep,Glob) but change nothing, in 15 turns and $2 at most, with REVIEW.md.
    return build_command(load_prompt("review_diff"), schema, tools="Read,Grep,Glob", max_turns=15, max_usd=2,
                         review_rules=True)


#   Good practice: Give a CI review the project's rules (CLAUDE.md) with the diff: start it in the project folder or pass them in, as the model knows only what is in its context.

#   Bad practice: Piping in the diff alone, from a folder with no CLAUDE.md: the reviewer doesn't know the house rules, so a float money amount slips past the whole-cents rule.

# We define review_diff(): it reviews the pull request's diff and returns the run's JSON envelope (-> dict); replay names the saved reply used without --live.
def review_diff(replay: str = "headless/review") -> dict:
    # Step 3:

    # We read the pull request's diff, shop/first_push/change.diff, as text.
    diff = (FIRST_PUSH / "change.diff").read_text(encoding="utf-8")

    # run() pipes the diff in on stdin, in FIRST_PUSH (so shop/CLAUDE.md loads), and returns the one JSON envelope `claude -p` prints, or a saved one from replays/.
    return run(review_command(), replay, stdin=diff, cwd=FIRST_PUSH)


#   Good practice: Check that a headless run finished with data (subtype success, no is_error, a structured_output) before you read its findings.

#   Bad practice: Treating a missing findings list as an empty one: a run that hit its turn limit or failed to sign in then passes the pull request as clean.

# We define why_unfinished(): it gives a reason not to use this run, as text, or None when it finished with data (-> str | None).
def why_unfinished(envelope: dict) -> str | None:
    # Step 4:

    # If subtype is not "success" (get() gives None when it is missing), we return the subtype, or "no output" when there is none.
    if envelope.get("subtype") != "success":
        return envelope.get("subtype") or "no output"

    # A sign-in or API error can still say "success" in subtype, so if is_error is set we return "is_error:" with the result text.
    if envelope.get("is_error"):
        return f"is_error: {envelope.get('result')}"

    # A run that answered in plain text, or declined, has no structured_output to read, so we say so.
    if not envelope.get("structured_output"):
        return "no structured_output"

    # Only now is there a review to read, so we return None: no reason not to use it.
    return None


def ask(prompt: str, schema: dict, replay: str, stdin: str = "", cwd: Path = ROOT,
        review_rules: bool = False) -> dict:
    """One finished run for the other pages, with no tools: all Claude needs is in the prompt and on stdin.
    Returns the envelope; the answer is in ["structured_output"]."""
    envelope = run(build_command(prompt, schema, review_rules=review_rules), replay, stdin, cwd)
    if why := why_unfinished(envelope):
        sys.exit(f"claude -p did not finish: {why} {envelope.get('errors') or ''}")
    return envelope


# We define main(): it runs the five steps and prints each one: the fields of a finding, the command, the review of the diff, the check that each run finished, and the findings.
def main() -> None:
    # explained() gets one note for each step number and returns say(), a print() that writes the note above the first line starting with that [n].
    say = explained({
        1: "Without a schema, each run words its review differently, and a script can't post it as comments.",
        2: "-p runs once and exits, so the job never waits for a person. The two --max limits stop a run that goes in circles.",
        3: "The diff is piped in and one JSON object comes back. It is an envelope: facts about the run, with the review inside.",
        4: "Check that the run finished before you read the review. Otherwise a failed run can look like \"no findings\".",
        5: "The findings are data in structured_output, so a script can use them. The result field is text for people.",
    })

    # We read the fields every finding must have: the "required" list inside schemas/findings.json.
    fields = load_schema("findings")["properties"]["findings"]["items"]["required"]

    # We print the heading of step 1.
    say("[1] each finding has:")

    # note() prints the field names joined by ", ", indented and wrapped to fit.
    note(", ".join(fields))

    # review_command() builds the full command for the pull request.
    cmd = review_command()

    # We print the start of the command, with placeholders for the prompt and the schema text, which are too long to show.
    say("[2] claude -p <prompt> --output-format json\n      --json-schema <schema text>")

    # We print the rest of the command on three lines: the words cmd[7:11] (the tools and dontAsk), cmd[11:15] (the caps) and cmd[15:18] (the model and --strict-mcp-config).
    print("      " + " ".join(cmd[7:11]) + "\n      " + " ".join(cmd[11:15]) + "\n      " + " ".join(cmd[15:18]))

    # We print the last option, cmd[18] (--append-system-prompt), with a placeholder for the text of REVIEW.md (REVIEW_RULES.name).
    print(f"      {cmd[18]} <{REVIEW_RULES.name} text>")

    # review_diff() reviews the diff and returns the run's envelope.
    envelope = review_diff()

    # We print which source answered (SOURCE) and the envelope's main fields.
    say(f"[3] {SOURCE}: envelope with subtype, is_error,\n      session_id, result, structured_output ...")

    # runs holds each run to check, by name, starting with this review.
    runs = {"this review": envelope}

    # Without --live we add four saved runs that failed in four ways, to see each one caught (`|=` adds a dict to runs; the braces are a short for loop that builds a dict).
    if not LIVE:
        runs |= {name: run(cmd, f"headless/{name}") for name in ("max_turns", "max_budget", "api_error", "no_data")}

    # For each run we print NOT USABLE with the reason from why_unfinished() (`:=` keeps it in why), or "finished, usable".
    for name, result in runs.items():
        say(f"[4] {name}: " + (f"NOT USABLE ({why})" if (why := why_unfinished(result)) else "finished, usable"))

    # If this review did not finish, we stop with SystemExit, so the build fails instead of passing.
    if why_unfinished(envelope):
        raise SystemExit("The review did not finish, so the build should fail, not pass.")

    #   Good practice: Read the answer from structured_output, not from the result text, when you run claude -p with --json-schema; the result is a sentence for people.

    #   Bad practice: Parsing findings out of the result sentence ("Done. The review is in the structured output."): it holds none of them, and its wording changes run to run.

    # Step 5:

    # The findings are data, so we read them from structured_output, not from the result text.
    findings = envelope["structured_output"]["findings"]

    # We print how many findings are ready to post.
    say(f"[5] {len(findings)} findings, ready to post:")

    # note() prints one finding per line: its severity, file:line and the issue.
    for f in findings:
        note(f"{f['severity']} {f['file']}:{f['line']} {f['issue']}")


if __name__ == "__main__":
    main()
