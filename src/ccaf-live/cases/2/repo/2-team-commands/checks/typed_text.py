"""
What you type after a command's name, and the prompt that Claude gets.

  prompt_for(command, "src/api/loans.ts")   the text, your words filled in
  files_added(prompt)                       the files a line with @ adds
  may_use(command, "Edit(src/a.ts)")        what its tool lists say

A line with !`...` stays as it is here.
  - Claude Code runs that command first and puts its output there.
"""

from __future__ import annotations

import re
import shlex
from fnmatch import fnmatchcase
from pathlib import Path

from checks.discovery import PROJECT, Command

# One pass over the text, longest form first:
# $ARGUMENTS[1] is the long form of $1.
# So a $1 that somebody types is never filled in again.
# One backslash in front keeps the dollar sign: \$0 becomes $0. Two don't.
PLACEHOLDER = re.compile(r"(\\*)\$(ARGUMENTS\[\d+\]|ARGUMENTS|\d+|[A-Za-z_]\w*)")
NO_PLACE = re.compile(r"\w|\.\d")  # behind a number: $1.00 is a price, so it stays as it is


def words_of(typed: str) -> list[str]:
    """Split as a shell does it: "two words" in quotes are one word."""
    try:
        return shlex.split(typed)
    except ValueError:  # a quote that nobody closed; Claude Code can keep the rest as one word here
        return typed.split()


def prompt_for(command: Command, typed: str) -> str:
    """The text of the command file with the typed words in it."""
    words, received = words_of(typed), False
    names = command.fields.get("arguments") or []
    names = names.split() if isinstance(names, str) else names

    def fill(found: re.Match) -> str:
        nonlocal received
        backslashes, token = found.groups()
        if not token[0].isdigit() and not token.startswith("ARGUMENTS") and token not in names:
            return found[0]  # a $word that is no argument of this command, such as $HOME
        if backslashes == "\\":
            return f"${token}"
        if token.isdigit() and NO_PLACE.match(found.string, found.end()):
            return found[0]
        if token == "ARGUMENTS":
            received = True
            return backslashes + typed
        place = names.index(token) if token in names else int(token.strip("ARGUMENTS[]"))
        if place >= len(words) and token not in names:
            return found[0]  # no word there: a number stays as it is, a name becomes empty and still counts as filled in
        received = True
        return backslashes + (words[place] if place < len(words) else "")

    # Step 5: Stop manually formatting review prompts: fill the words typed after the command into its text.
    #
    #   Developers spent 5 minutes writing the same review prompt and naming the files each time; now Ben types /review src/api/loans.ts, and that path takes the place of $ARGUMENTS in review.md.
    #
    #   Good practice: turn a prompt you keep retyping into a command file with $ARGUMENTS where the file name goes; then /review path/to/file asks the same way every time.
    #   Bad practice: retyping the review prompt by hand each time: it costs minutes, and each person's wording asks Claude for something slightly different.
    #
    #   So one command file serves every file or ticket somebody names: prompt_for(command, typed) puts the typed words into the command's text.
    # PLACEHOLDER.sub(fill, command.text) puts in all the words for $ARGUMENTS, one word for $0 or $1, and a word for each name in the arguments field.
    prompt = PLACEHOLDER.sub(fill, command.text)
    # When no placeholder took the words, they go at the end after ARGUMENTS:, as Ivy's /plain-words shows.
    if typed and not received:
        prompt += f"\n\nARGUMENTS: {typed}"
    return prompt


def files_added(prompt: str, project: Path = PROJECT) -> list[str]:
    """The files named with @ in a prompt. Claude Code adds each one whole, its --- part included."""
    return [name for name in re.findall(r"(?:^|\s)@([^\s`]+)", prompt) if (project / name).is_file()]


def tool_rules(value: object) -> list[str]:
    """'Edit Bash(git diff *)' -> ['Edit', 'Bash(git diff *)']. Commas and lists work too."""
    return re.findall(r"\w+(?:\([^)]*\))?", " ".join(value) if isinstance(value, list) else str(value or ""))


def may_use(command: Command, call: str) -> str:
    """What the command's own two lists say about one call. The older reading: allowed-tools limits a command to those
    tools. Today it only saves the question before them, and disallowed-tools is the list that blocks."""
    def on(field: str) -> bool:
        rules = tool_rules(command.fields.get(field))
        return any(rule == call.split("(")[0] or fnmatchcase(call, rule) or call == rule.replace(" *)", ")") for rule in rules)

    return "blocked" if on("disallowed-tools") else "approved ahead of time" if on("allowed-tools") else "your normal permission rules"
