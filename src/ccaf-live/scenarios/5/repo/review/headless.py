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

# build_command(): builds one claude -p command, as a list of words; dontAsk turns down what needs a person's yes, and --max-turns and --max-budget-usd stop runs in circles.
#   def build_command(...)      makes a function with this name;
#                               review_command() and ask() run it
#   prompt: str                 input: the prompt, the text of
#                               prompts/review_diff.md
#   schema: dict                input: the shape of the answer, from
#                               schemas/findings.json
#   tools: str = ""             input: the tools it may use,
#                               "Read,Grep,Glob"; none when left out
#   max_turns: int = 5          input: the most turns, 15; 5 when left out
#   max_usd: float = 1          input: the most dollars, 2; 1 when left out
#   review_rules: bool = False  input: True adds REVIEW.md to the system
#                               prompt; False when left out
#   -> list[str]                returns the words: ["claude", "-p", ...]
def build_command(prompt: str, schema: dict, tools: str = "", max_turns: int = 5, max_usd: float = 1,
                  review_rules: bool = False) -> list[str]:
    # Step 2:

    # json.dumps() writes the schema as JSON text, the way --json-schema takes it.
    schema_text = json.dumps(schema)

    # str() writes the turn cap as text: 15 becomes "15".
    turns_text = str(max_turns)

    # str() writes the cap in dollars as text: 2 becomes "2".
    budget_text = str(max_usd)

    # If review_rules is True, the rules of REVIEW.md, read by load_rules(), go into the system prompt with --append-system-prompt.
    if review_rules:
        rules_option = ["--append-system-prompt", load_rules()]
    else:
        # If not, the command gets no rules: an empty list.
        rules_option = []

    # We return -p, the prompt, JSON in the schema's shape, --tools, dontAsk, both caps, --model, --strict-mcp-config (no MCP servers from settings files), and the rules option.
    #   "-p", prompt                    run once with this prompt, then exit
    #   "--permission-mode", "dontAsk"  turn down what needs a person's yes
    #   "--max-turns", turns_text       stop after 15 turns
    #   "--max-budget-usd", ...         stop after $2
    #   *rules_option                   lays out its words, or none
    return ["claude", "-p", prompt,
            "--output-format", "json", "--json-schema", schema_text,
            "--tools", tools, "--permission-mode", "dontAsk",
            "--max-turns", turns_text, "--max-budget-usd", budget_text,
            "--model", MODEL, "--strict-mcp-config",
            *rules_option]


#   Good practice: Pass a JSON schema (--output-format json with --json-schema) whenever a script, not a person, reads the model's answer, so every run has the same fields.

#   Bad practice: Asking for the review in plain words and parsing the text: each run words it differently, so the script breaks the first time the wording changes.

# review_command(): builds the command for a whole pull request, which may look things up in the checkout but change nothing.
#   def review_command()  makes a function with this name; review_diff()
#                         and main() run it
#   -> list[str]          returns the command's words: ["claude", "-p",
#                         ..., "--tools", "Read,Grep,Glob", ...]
def review_command() -> list[str]:
    # Step 1:

    # load_schema("findings") reads schemas/findings.json, the shape every finding must have.
    schema = load_schema("findings")

    # load_prompt("review_diff") reads prompts/review_diff.md, the prompt without its notes for people.
    prompt = load_prompt("review_diff")

    # We return build_command(): the run may look things up (Read,Grep,Glob) but change nothing, in 15 turns and $2 at most, with REVIEW.md.
    return build_command(prompt, schema, tools="Read,Grep,Glob", max_turns=15, max_usd=2,
                         review_rules=True)


#   Good practice: Give a CI review the project's rules (CLAUDE.md) with the diff: start it in the project folder or pass them in, as the model knows only what is in its context.

#   Bad practice: Piping in the diff alone, from a folder with no CLAUDE.md: the reviewer doesn't know the house rules, so a float money amount slips past the whole-cents rule.

# review_diff(): reviews the pull request's diff and returns the run's JSON envelope.
#   def review_diff(...)             makes a function with this name;
#                                    main() and ci/pipeline.py run it
#   replay: str = "headless/review"  input: the saved reply used
#                                    without --live; this one when left out
#   -> dict                          returns the envelope: subtype,
#                                    is_error, ..., structured_output
def review_diff(replay: str = "headless/review") -> dict:
    # Step 3:

    # We read the pull request's diff, shop/first_push/change.diff, as text.
    diff = (FIRST_PUSH / "change.diff").read_text(encoding="utf-8")

    # review_command() builds the command for the whole pull request.
    command = review_command()

    # run() pipes the diff in on stdin, in FIRST_PUSH (so shop/CLAUDE.md loads), and returns the one JSON envelope `claude -p` prints, or a saved one from replays/.
    return run(command, replay, stdin=diff, cwd=FIRST_PUSH)


#   Good practice: Check that a headless run finished with data (subtype success, no is_error, a structured_output) before you read its findings.

#   Bad practice: Treating a missing findings list as an empty one: a run that hit its turn limit or failed to sign in then passes the pull request as clean.

# why_unfinished(): gives a reason not to use this run, or None when it finished with data.
#   def why_unfinished(...)  makes a function with this name; ask(),
#                            main() and ci/gate.py run it
#   envelope: dict           input: what one `claude -p` run printed:
#                            {"subtype": "success", "is_error": false, ...}
#   -> str | None            returns the reason, "error_max_turns", or None
def why_unfinished(envelope: dict) -> str | None:
    # Step 4:

    # If subtype is not "success" (get() gives None when it is missing), we return the subtype, or "no output" when there is none.
    #   envelope.get("subtype")  the subtype: "error_max_turns"
    #   or "no output"           this text when there is no subtype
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


# main(): runs the five steps and prints each one: the fields of a finding, the command, the review of the diff, the check that each run finished, and the findings.
#   def main()  makes a function with this name; python -m review.headless
#               runs it, with --live for the real `claude` command
#   -> None     returns nothing: it prints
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
    #   load_schema("findings")     schemas/findings.json, as a dict
    #   ["properties"]["findings"]  the findings list it describes
    #   ["items"]["required"]       the fields of each finding: "file", ...
    fields = load_schema("findings")["properties"]["findings"]["items"]["required"]

    # We print the heading of step 1.
    say("[1] each finding has:")

    # note() prints the field names joined by ", ", indented and wrapped to fit.
    note(", ".join(fields))

    # review_command() builds the full command for the pull request.
    cmd = review_command()

    # We print the start of the command, with placeholders for the prompt and the schema text, which are too long to show.
    say("[2] claude -p <prompt> --output-format json\n      --json-schema <schema text>")

    # We join the words cmd[7:11], the tools and dontAsk, into one text with spaces between them.
    tool_words = " ".join(cmd[7:11])

    # We join the words cmd[11:15], the two caps, the same way.
    cap_words = " ".join(cmd[11:15])

    # We join the words cmd[15:18], the model and --strict-mcp-config, the same way.
    model_words = " ".join(cmd[15:18])

    # We print the three texts on three lines, each indented by six spaces.
    print("      " + tool_words + "\n      " + cap_words + "\n      " + model_words)

    # We print the last option, cmd[18] (--append-system-prompt), with a placeholder for the text of REVIEW.md (REVIEW_RULES.name).
    print(f"      {cmd[18]} <{REVIEW_RULES.name} text>")

    # review_diff() reviews the diff and returns the run's envelope.
    envelope = review_diff()

    # We print which source answered (SOURCE) and the envelope's main fields.
    say(f"[3] {SOURCE}: envelope with subtype, is_error,\n      session_id, result, structured_output ...")

    # runs holds each run to check, by name, starting with this review.
    runs = {"this review": envelope}

    # Without --live we add four saved runs that failed in four ways, to see each one caught (`|=` adds a dict to runs; the braces are a short for loop that builds a dict).
    #   for name in (...)             "max_turns", ..., "no_data", in order
    #   run(cmd, f"headless/{name}")  its saved run, from replays/headless/
    #   runs |= {...}                 adds each name with its run to runs
    if not LIVE:
        runs |= {name: run(cmd, f"headless/{name}") for name in ("max_turns", "max_budget", "api_error", "no_data")}

    # We go through the runs one at a time, each with its name.
    for name, result in runs.items():
        # why_unfinished() gives a reason not to use this run, or None when it finished with data.
        why = why_unfinished(result)

        # If there is a reason, the run is NOT USABLE, and the verdict says why: "NOT USABLE (error_max_turns)".
        if why:
            verdict = f"NOT USABLE ({why})"
        else:
            # If not, the run finished with data and its review can be used.
            verdict = "finished, usable"

        # We print the run's name and its verdict: "[4] max_turns: NOT USABLE (error_max_turns)".
        say(f"[4] {name}: " + verdict)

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
