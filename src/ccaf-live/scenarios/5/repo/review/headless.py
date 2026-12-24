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

def build_command(prompt: str, schema: dict, tools: str = "", max_turns: int = 5, max_usd: float = 1,
                  review_rules: bool = False) -> list[str]:
    # Step 2:

    return ["claude", "-p", prompt,
            # --output-format json prints one JSON envelope; --json-schema takes the schema's text, json.dumps(schema), not a file name.
            "--output-format", "json", "--json-schema", json.dumps(schema),
            # --tools lists every tool Claude may use, and dontAsk turns down whatever would need a person's yes instead of waiting.
            "--tools", tools, "--permission-mode", "dontAsk",
            # --max-turns and --max-budget-usd make Claude Code itself stop a run that goes in circles. Spend is an estimate, so a run can end a little above.
            "--max-turns", str(max_turns), "--max-budget-usd", str(max_usd),
            # --strict-mcp-config ignores the MCP servers of settings files, so a CI run starts no tool server nobody asked for.
            "--model", MODEL, "--strict-mcp-config",
            # --append-system-prompt adds load_rules(), the text of REVIEW.md, to Claude Code's own prompt; --system-prompt would replace it.
            *(["--append-system-prompt", load_rules()] if review_rules else [])]


#   Good practice: Pass a JSON schema (--output-format json with --json-schema) whenever a script, not a person, reads Claude's answer, so every run has the same fields.

#   Bad practice: Asking for the review in plain words and parsing the text: each run words it differently, so the script breaks the first time the wording changes.

def review_command() -> list[str]:
    """The command for a whole pull request. It may look things up in the checkout, but change nothing."""
    # Step 1:

    schema = load_schema("findings")
    # load_prompt("review_diff") is the prompt without its notes for people. Claude may look things up (Read,Grep,Glob) but change nothing, in 15 turns and $2 at most.
    return build_command(load_prompt("review_diff"), schema, tools="Read,Grep,Glob", max_turns=15, max_usd=2,
                         review_rules=True)


#   Good practice: Give a CI review the project's rules (CLAUDE.md) with the diff: start it in the project folder or pass them in, as Claude knows only what is in its context.

#   Bad practice: Piping in the diff alone, from a folder with no CLAUDE.md: the reviewer doesn't know the house rules, so a float money amount slips past the whole-cents rule.

def review_diff(replay: str = "headless/review") -> dict:
    # Step 3:

    diff = (FIRST_PUSH / "change.diff").read_text(encoding="utf-8")
    # run(review_command(), replay, stdin=diff, cwd=FIRST_PUSH) returns the one JSON envelope `claude -p` prints, or a saved one from replays/.
    return run(review_command(), replay, stdin=diff, cwd=FIRST_PUSH)


#   Good practice: Check that a headless run finished with data (subtype success, no is_error, a structured_output) before you read its findings.

#   Bad practice: Treating a missing findings list as an empty one: a run that hit its turn limit or failed to sign in then passes the pull request as clean.

def why_unfinished(envelope: dict) -> str | None:
    """A reason not to use this run, or None when it finished with data."""
    # Step 4:

    if envelope.get("subtype") != "success":
        return envelope.get("subtype") or "no output"
    # A sign-in or API error can still say "success" in subtype, so is_error is checked too.
    if envelope.get("is_error"):
        return f"is_error: {envelope.get('result')}"
    # A run that answered in plain text, or declined, has no structured_output to read.
    if not envelope.get("structured_output"):
        return "no structured_output"
    # Only now is there a review to read.
    return None


def ask(prompt: str, schema: dict, replay: str, stdin: str = "", cwd: Path = ROOT,
        review_rules: bool = False) -> dict:
    """One finished run for the other pages, with no tools: all Claude needs is in the prompt and on stdin.
    Returns the envelope; the answer is in ["structured_output"]."""
    envelope = run(build_command(prompt, schema, review_rules=review_rules), replay, stdin, cwd)
    if why := why_unfinished(envelope):
        sys.exit(f"claude -p did not finish: {why} {envelope.get('errors') or ''}")
    return envelope


def main() -> None:
    say = explained({
        1: "Without a schema, each run words its review differently, and a script can't post it as comments.",
        2: "-p runs once and exits, so the job never waits for a person. The two --max limits stop a run that goes in circles.",
        3: "The diff is piped in and one JSON object comes back. It is an envelope: facts about the run, with the review inside.",
        4: "Check that the run finished before you read the review. Otherwise a failed run can look like \"no findings\".",
        5: "The findings are data in structured_output, so a script can use them. The result field is text for people.",
    })

    fields = load_schema("findings")["properties"]["findings"]["items"]["required"]
    say("[1] each finding has:")
    note(", ".join(fields))

    cmd = review_command()
    say("[2] claude -p <prompt> --output-format json\n      --json-schema <schema text>")
    print("      " + " ".join(cmd[7:11]) + "\n      " + " ".join(cmd[11:15]) + "\n      " + " ".join(cmd[15:18]))
    print(f"      {cmd[18]} <{REVIEW_RULES.name} text>")

    envelope = review_diff()
    say(f"[3] {SOURCE}: envelope with subtype, is_error,\n      session_id, result, structured_output ...")

    runs = {"this review": envelope}
    if not LIVE:  # four ways a run can fail, saved so you can see each one being caught
        runs |= {name: run(cmd, f"headless/{name}") for name in ("max_turns", "max_budget", "api_error", "no_data")}
    for name, result in runs.items():
        say(f"[4] {name}: " + (f"NOT USABLE ({why})" if (why := why_unfinished(result)) else "finished, usable"))
    if why_unfinished(envelope):
        raise SystemExit("The review did not finish, so the build should fail, not pass.")

    #   Good practice: Read the answer from structured_output, not from the result text, when you run claude -p with --json-schema; the result is a sentence for people.

    #   Bad practice: Parsing findings out of the result sentence ("Done. The review is in the structured output."): it holds none of them, and its wording changes run to run.

    # Step 5:

    findings = envelope["structured_output"]["findings"]
    say(f"[5] {len(findings)} findings, ready to post:")
    # note(text) prints one finding per line: its severity, file:line and the issue.
    for f in findings:
        note(f"{f['severity']} {f['file']}:{f['line']} {f['issue']}")


if __name__ == "__main__":
    main()
