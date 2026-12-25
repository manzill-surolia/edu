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


# prompt_for(): the text of a command file, with the typed words put in place of its placeholders.
#   def prompt_for(...)  makes a function with this name; run_skill() in
#                        forked_skill.py runs it, and show_typed() too
#   command: Command     input: the command's file, /test:missing
#   typed: str           input: what was typed after the command's
#                        name, "src/lib/due-date.ts dueDate"
#   -> str               returns the prompt: "File: src/lib/due-date.ts,
#                        function: dueDate ..."
def prompt_for(command: Command, typed: str) -> str:
    # words_of(typed) splits the typed text into words as a shell does: ["src/lib/due-date.ts", "dueDate"].
    words = words_of(typed)

    # We set the flag received to False; it stays False until a placeholder takes the words.
    received = False

    # We take the names of the command's arguments from its `arguments` field, or an empty list if it has none.
    #   command.fields.get("arguments")  the field: ["ticket"], or None
    #   ... or []                        an empty list when it is empty
    names = command.fields.get("arguments") or []

    # A field written as one text, such as "file focus", is split into its words (split()); a list stays as it is.
    if isinstance(names, str):
        names = names.split()

    # fill(): re.sub calls it for each placeholder found, and the text it returns takes the placeholder's place.
    #   def fill(...)    a function inside prompt_for(); it can use words
    #   found: re.Match  input: one placeholder found, such as "$0"
    #   -> str           returns the text that goes in its place
    def fill(found: re.Match) -> str:
        # `nonlocal received` lets fill change the received flag of prompt_for.
        nonlocal received

        # found.groups() gives the backslashes in front of the $ and the placeholder's name after it; we fill two names at once.
        #   backslashes  "" for "$0", one \ for "\$0"
        #   token        what follows the $: "0", "ARGUMENTS" or "ticket"
        backslashes, token = found.groups()

        # A $word that is not a number, not ARGUMENTS and not one of this command's names, such as $HOME, is no argument: we return it as it is.
        #   not token[0].isdigit()     its first character is no digit
        #   not token.startswith(...)  it doesn't start with ARGUMENTS
        #   token not in names         it isn't one of the names
        #   found[0]                   the whole text found: "$HOME"
        if not token[0].isdigit() and not token.startswith("ARGUMENTS") and token not in names:
            return found[0]

        # One backslash in front keeps the dollar sign: we return the placeholder without the backslash, not filled in.
        if backslashes == "\\":
            return f"${token}"

        # A number followed by a letter or by .digits, such as the price $1.00, is no placeholder, so it stays as it is.
        #   token.isdigit()      True for "1", the number in "$1"
        #   NO_PLACE.match(...)  finds a letter or .digits right after it
        #   found.string         the whole text of the command
        #   found.end()          where the placeholder ends in that text
        if token.isdigit() and NO_PLACE.match(found.string, found.end()):
            return found[0]

        # $ARGUMENTS takes everything that was typed.
        if token == "ARGUMENTS":
            # We note that the words were received, so they are not added again at the end.
            received = True

            # We return the backslashes, if any, followed by the whole typed text.
            return backslashes + typed

        # If the token is one of this command's names, such as "ticket", its place is its index in names.
        if token in names:
            place = names.index(token)
        else:
            # If not, strip() takes the letters and brackets off the ends of the token ("1", or "ARGUMENTS[1]" for $ARGUMENTS[1]), and leaves the number: "1".
            number = token.strip("ARGUMENTS[]")

            # int() turns that text into a number: 1.
            place = int(number)

        # No word there: a number stays as it is; a name goes on below, becomes empty and still counts as filled in.
        #   place >= len(words)  nothing was typed at that place
        #   token not in names   the token is a number, not a name
        if place >= len(words) and token not in names:
            return found[0]

        # We note that the words were received.
        received = True

        # If a word was typed at that place, we return it (counting from 0), with the backslashes in front.
        if place < len(words):
            return backslashes + words[place]

        # Nothing was typed there, so we return only the backslashes: the name's placeholder becomes empty.
        return backslashes

    #   Good practice: turn a prompt you keep retyping into a command file with $ARGUMENTS where the file name goes; then /review path/to/file asks the same way every time.

    #   Bad practice: retyping the review prompt by hand each time: it costs minutes, and each person's wording asks the model for something slightly different.

    # Step 5:

    # PLACEHOLDER.sub(fill, command.text) goes over the command's text once and replaces every placeholder with what fill() returns.
    prompt = PLACEHOLDER.sub(fill, command.text)

    # When no placeholder took the words, they go at the end after ARGUMENTS:, as Ivy's /plain-words shows.
    #   typed          something was typed: "due dates"
    #   not received   no placeholder took it
    #   prompt += ...  adds the text at the end of prompt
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
