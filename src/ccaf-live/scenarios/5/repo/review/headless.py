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


def build_command(prompt: str, schema: dict, tools: str = "", max_turns: int = 5, max_usd: float = 1,
                  review_rules: bool = False) -> list[str]:
    # Step 2: Build a `claude -p` command that runs once, within limits.
    #   Why: a CI job never waits for a person and must not run forever.
    #   - --tools, --strict-mcp-config and dontAsk limit what it may use.
    #   - --max-turns and --max-budget-usd stop a run that goes in circles.
    #     Spend is an estimate, so a run can end a little above its budget.
    #   - --json-schema takes the schema's text, not a file name.
    #     --append-system-prompt adds REVIEW.md; --system-prompt would replace
    #     Claude Code's own.
    return ["claude", "-p", prompt,
            "--output-format", "json", "--json-schema", json.dumps(schema),
            "--tools", tools, "--permission-mode", "dontAsk",
            "--max-turns", str(max_turns), "--max-budget-usd", str(max_usd),
            "--model", MODEL, "--strict-mcp-config",
            *(["--append-system-prompt", load_rules()] if review_rules else [])]


def review_command() -> list[str]:
    """The command for a whole pull request. It may look things up in the checkout, but change nothing."""
    # Step 1: Fix the review's shape with a JSON schema.
    #   Why: without it each run words its review differently,
    #   and a script can't post it.
    #   - Every finding has a file, a line, a severity and a fix.
    schema = load_schema("findings")
    return build_command(load_prompt("review_diff"), schema, tools="Read,Grep,Glob", max_turns=15, max_usd=2,
                         review_rules=True)


def review_diff(replay: str = "headless/review") -> dict:
    # Step 3: Pipe the diff in on stdin, and run in the shop's folder.
    #   Why: there Claude Code loads shop/CLAUDE.md.
    #   - One JSON object comes back: the envelope around the review.
    diff = (FIRST_PUSH / "change.diff").read_text(encoding="utf-8")
    return run(review_command(), replay, stdin=diff, cwd=FIRST_PUSH)


def why_unfinished(envelope: dict) -> str | None:
    """A reason not to use this run, or None when it finished with data."""
    # Step 4: Check that the run finished before reading the review.
    #   Why: a failed run must not look like "no findings".
    #   - A sign-in or API error still says "success" in subtype,
    #     so is_error is checked too.
    #   - A declined request can end with no structured_output.
    if envelope.get("subtype") != "success":
        return envelope.get("subtype") or "no output"
    if envelope.get("is_error"):
        return f"is_error: {envelope.get('result')}"
    if not envelope.get("structured_output"):
        return "no structured_output"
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

    # Step 5: Read the findings from structured_output.
    #   Why: the result field is text for people, so don't parse it.
    findings = envelope["structured_output"]["findings"]
    say(f"[5] {len(findings)} findings, ready to post:")
    for f in findings:
        note(f"{f['severity']} {f['file']}:{f['line']} {f['issue']}")


if __name__ == "__main__":
    main()
