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


# We define prompt_for(): it returns the text of the command file with the typed words put in place of its placeholders.
def prompt_for(command: Command, typed: str) -> str:
    # words_of(typed) splits the typed text into words as a shell does; received stays False until a placeholder takes the words.
    words, received = words_of(typed), False

    # We take the names of the command's arguments from its `arguments` field, or an empty list if it has none.
    names = command.fields.get("arguments") or []

    # A field written as one text, such as "file focus", is split into its words; a list stays as it is.
    names = names.split() if isinstance(names, str) else names

    # We define fill(): re.sub calls it for each placeholder found, and the text it returns takes the placeholder's place.
    def fill(found: re.Match) -> str:
        # `nonlocal received` lets fill change the received flag of prompt_for.
        nonlocal received

        # found.groups() gives the backslashes in front of the $ and the placeholder's name after it.
        backslashes, token = found.groups()

        # A $word that is not a number, not ARGUMENTS and not one of this command's names, such as $HOME, is no argument: we return it as it is (found[0]).
        if not token[0].isdigit() and not token.startswith("ARGUMENTS") and token not in names:
            return found[0]

        # One backslash in front keeps the dollar sign: we return the placeholder without the backslash, not filled in.
        if backslashes == "\\":
            return f"${token}"

        # A number followed by a letter or by .digits (NO_PLACE.match right after it), such as the price $1.00, is no placeholder, so it stays as it is.
        if token.isdigit() and NO_PLACE.match(found.string, found.end()):
            return found[0]

        # $ARGUMENTS takes everything that was typed.
        if token == "ARGUMENTS":
            # We note that the words were received, so they are not added again at the end.
            received = True

            # We return the backslashes, if any, followed by the whole typed text.
            return backslashes + typed

        # A named argument's place is its index in names; otherwise it is the number in $1 or $ARGUMENTS[1] (strip removes the letters and brackets).
        place = names.index(token) if token in names else int(token.strip("ARGUMENTS[]"))

        # No word there: a number stays as it is; a name goes on below, becomes empty and still counts as filled in.
        if place >= len(words) and token not in names:
            return found[0]

        # We note that the words were received.
        received = True

        # We return the word at that place (counting from 0), or an empty text when nothing was typed there.
        return backslashes + (words[place] if place < len(words) else "")

    #   Good practice: turn a prompt you keep retyping into a command file with $ARGUMENTS where the file name goes; then /review path/to/file asks the same way every time.

    #   Bad practice: retyping the review prompt by hand each time: it costs minutes, and each person's wording asks the model for something slightly different.

    # Step 5:

    # PLACEHOLDER.sub(fill, command.text) goes over the command's text once and replaces every placeholder with what fill() returns.
    prompt = PLACEHOLDER.sub(fill, command.text)

    # When no placeholder took the words, they go at the end after ARGUMENTS:, as Ivy's /plain-words shows.
    if typed and not received:
        prompt += f"\n\nARGUMENTS: {typed}"

    # We return the prompt the model gets.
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
