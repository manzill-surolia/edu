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
    # Step 2: Run Claude Code in CI with the -p flag to prevent interactive input hangs, and cap its turns and spend.
    #
    #   Integrating Claude Code into a pipeline means nobody sits at the keyboard. If Claude stopped to ask "May I run this command?", the CI job would hang until it timed out, and a run that keeps reading file after file would keep spending. So the command has to settle every question in advance and carry its own limits.
    #
    #   Good practice: Run Claude Code in CI with -p, a fixed tool list, a permission mode that never asks (dontAsk), and --max-turns and --max-budget-usd caps.
    #   Bad practice: Starting Claude Code in CI without -p, or without the caps: it waits for input nobody will type, and a run that goes in circles keeps spending.
    #
    #   So build_command(prompt, schema, tools, max_turns, max_usd, review_rules) writes one `claude -p` command that runs once and exits, may use only the tools it is given, and stops itself at its turn and budget limits.
    # "claude -p prompt" runs the prompt once, with no one to answer questions, and exits.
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


def review_command() -> list[str]:
    """The command for a whole pull request. It may look things up in the checkout, but change nothing."""
    # Step 1: Produce machine-parseable structured findings with --output-format json and --json-schema.
    #
    #   A script, not a person, reads the review in CI. Asked in plain words, one run writes "Looks fine, but payments.py line 16 ..." and the next a bullet list, and no script can post either one. A schema fixes the shape instead: every finding has a file, a line, a symbol, a category, a severity, an issue and a fix.
    #
    #   Good practice: Pass a JSON schema (--output-format json with --json-schema) whenever a script, not a person, reads Claude's answer, so every run has the same fields.
    #   Bad practice: Asking for the review in plain words and parsing the text: each run words it differently, so the script breaks the first time the wording changes.
    #
    #   So review_command() asks for the review in the shape of schemas/findings.json and hands it to build_command(prompt, schema, tools, max_turns, max_usd, review_rules).
    # load_schema("findings") reads schemas/findings.json, the fields every finding must have.
    schema = load_schema("findings")
    # load_prompt("review_diff") is the prompt without its notes for people. Claude may look things up (Read,Grep,Glob) but change nothing, in 15 turns and $2 at most.
    return build_command(load_prompt("review_diff"), schema, tools="Read,Grep,Glob", max_turns=15, max_usd=2,
                         review_rules=True)


def review_diff(replay: str = "headless/review") -> dict:
    # Step 3: Give CI-invoked Claude Code its project context: pipe the diff in and start it in the shop's folder.
    #
    #   A reviewer who sees only the diff does not know the shop's own rules, for example that all money is whole cents, so a float amount would slip past. Claude Code reads such rules by itself from the CLAUDE.md files of the folder it starts in and of the folders above it.
    #
    #   Good practice: Give a CI review the project's rules (CLAUDE.md) with the diff: start it in the project folder or pass them in, as Claude knows only what is in its context.
    #   Bad practice: Piping in the diff alone, from a folder with no CLAUDE.md: the reviewer doesn't know the house rules, so a float money amount slips past the whole-cents rule.
    #
    #   So review_diff(replay) sends the diff on stdin and starts the run in shop/first_push/, under shop/CLAUDE.md, through run(cmd, replay, stdin, cwd).
    # change.diff in FIRST_PUSH (shop/first_push/) is the pull request: the text Claude reviews.
    diff = (FIRST_PUSH / "change.diff").read_text(encoding="utf-8")
    # run(review_command(), replay, stdin=diff, cwd=FIRST_PUSH) returns the one JSON envelope `claude -p` prints, or a saved one from replays/.
    return run(review_command(), replay, stdin=diff, cwd=FIRST_PUSH)


def why_unfinished(envelope: dict) -> str | None:
    """A reason not to use this run, or None when it finished with data."""
    # Step 4: Check that automated pipeline runs finished before reading their findings.
    #
    #   A run that hit its turn limit, ran out of budget or could not sign in has no review in it. If the script read that as "no findings", the broken run would pass the pull request as clean. A run that did not finish must never look like a run that found nothing.
    #
    #   Good practice: Check that a headless run finished with data (subtype success, no is_error, a structured_output) before you read its findings.
    #   Bad practice: Treating a missing findings list as an empty one: a run that hit its turn limit or failed to sign in then passes the pull request as clean.
    #
    #   So before ask() or ci/gate.py read a review, they ask why_unfinished(envelope) for the reason a run can't be used; it gives None when the run finished with data.
    # subtype says how the run ended, such as error_max_turns or error_max_budget_usd when one of its limits stopped it.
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

    # Step 5: Read the structured output, ready for automated posting as inline PR comments.
    #
    #   The envelope holds two answers. Its result is a sentence for people, such as "Done. The review is in the structured output.", while structured_output holds the findings as data in the schema's shape. Reading the sentence would mean guessing at words again.
    #
    #   Good practice: Read the answer from structured_output, not from the result text, when you run claude -p with --json-schema; the result is a sentence for people.
    #   Bad practice: Parsing findings out of the result sentence ("Done. The review is in the structured output."): it holds none of them, and its wording changes run to run.
    #
    #   So the findings come from envelope["structured_output"]["findings"], and main() prints each one as a pull request comment would show it, with note(text).
    # Each finding already has the fields of schemas/findings.json, so nothing is parsed out of text.
    findings = envelope["structured_output"]["findings"]
    say(f"[5] {len(findings)} findings, ready to post:")
    # note(text) prints one finding per line: its severity, file:line and the issue.
    for f in findings:
        note(f"{f['severity']} {f['file']}:{f['line']} {f['issue']}")


if __name__ == "__main__":
    main()
