"""
Small versions of Claude Code's built-in tools, for the Messages API.

Grep, Glob, Read, Edit, Write and Bash.
  TOOLS       six definitions, with the real tools' names and main fields
  Toolbox     the code behind them, for one conversation on one copy

In Claude Code and the Agent SDK the real ones are there; you write none.
  - Here you can read what each one does, and why it says no.
  - The texts have the six parts of descriptions/contracts.py,
    and tests/test_builtin.py checks them the same way.
"""

from __future__ import annotations

import posixpath
import re

from builtin.working_copy import WorkingCopy, run_tests
from descriptions.contracts import schema

TEST_COMMAND = "python -m unittest"
TEXT, YES_OR_NO = {"type": "string"}, {"type": "boolean"}
FILE = TEXT | {"description": "Written from the project's folder, such as portal/web.py"}


def tool(name: str, description: str, fields: dict, optional: dict | None = None) -> dict:
    return {"name": name, "description": description,
            "input_schema": schema(**fields, **(optional or {})) | {"required": list(fields)}}


TOOLS = [
    tool("Grep", """PURPOSE: Finds a word or a regular expression inside the files.
INPUT: pattern, such as pay_claim. If wanted: path, one folder or file to stay in. glob, only files with such a name, as *.py. \
output_mode, files_with_matches (file names, when you leave it out) or content (the lines).
RETURNS: text (one file or one file:line:text per line; "No matches found" is an answer, not an error).
USE WHEN: you know a word in the code and not the place, as in "Who calls net_amount?"
NOT FOR: files by their names: use Glob. All of one file: use Read.
EXAMPLE: "Where is pay_claim defined?" -> {"pattern": "def pay_claim", "output_mode": "content"}""",
         {"pattern": TEXT}, {"path": TEXT, "glob": TEXT, "output_mode": TEXT | {"enum": ["files_with_matches", "content"]}}),
    tool("Glob", """PURPOSE: Finds files by their names. It never looks inside one.
INPUT: pattern, such as portal/**/*.py. ** stands for any folders, * for any part of a name.
RETURNS: text (one file per line; "No files found" is an answer, not an error).
USE WHEN: you want to know which files there are, or which folder holds what.
NOT FOR: a word in the code, such as the name of a function: use Grep.
EXAMPLE: "Which tests are there?" -> {"pattern": "tests/**/test_*.py"}""", {"pattern": TEXT}),
    tool("Read", """PURPOSE: Opens one file and gives back all of it, with line numbers.
INPUT: file_path, such as portal/web.py.
RETURNS: text (number, tab, line; the number and the tab are not in the file).
USE WHEN: a search or an import has led to this file, or you are about to replace it.
NOT FOR: finding out where something is: use Grep.
EXAMPLE: "What does the button Pay call?" -> {"file_path": "portal/web.py"}""", {"file_path": FILE}),
    tool("Edit", """PURPOSE: Replaces one piece of text in a file. The rest of the file stays as it is.
INPUT: file_path. old_string, copied exactly from the file, with its spaces; it has to be there once. new_string. If wanted: \
replace_all, true to change every place.
RETURNS: text (how many places were changed).
USE WHEN: a part of a file has to change.
NOT FOR: a new file: use Write. A piece that no text nearby makes unique: use Read, then use Write.
EXAMPLE: "Keep closed claims for eleven years." -> {"file_path": "portal/archive.py", "old_string": "KEEP_YEARS = 10", "new_string": "KEEP_YEARS = 11"}""",
         {"file_path": FILE, "old_string": TEXT, "new_string": TEXT}, {"replace_all": YES_OR_NO}),
    tool("Write", """PURPOSE: Creates a file, or replaces everything in one.
INPUT: file_path. content, the whole text: what is missing in it is gone. A file that exists has to be read before.
RETURNS: text (that the file was written).
USE WHEN: the file is new, or Edit can't tell the place from others that look the same.
NOT FOR: one place in a file: use Edit.
EXAMPLE: "Make a form for a thank-you card." -> {"file_path": "forms/thanks.txt", "content": "Thank you for your letter."}""",
         {"file_path": FILE, "content": TEXT}),
    tool("Bash", f"""PURPOSE: Runs a command and shows what it prints.
INPUT: command. Only {TEST_COMMAND} is allowed here.
RETURNS: text (what the tests print; an error when one of them fails).
USE WHEN: something was changed, and you want to know if it works.
NOT FOR: looking for text with grep: use Grep. Showing a file with cat: use Read.
EXAMPLE: "Does it still work?" -> {{"command": "{TEST_COMMAND}"}}""", {"command": TEXT}),
]
KINDS = {"string": str, "boolean": bool}


class Refused(Exception):
    """A tool says no, in words that Claude can act on. It comes back as an error result, never as a crash."""


def problem_with(tool: dict, given: dict) -> str | None:
    """What is wrong with the input.

    Unlike descriptions/lookups.py, a field may be left out,
    and an empty text is fine: an Edit with an empty new_string
    takes something away.
    """
    rules = tool["input_schema"]
    fields = rules["properties"]
    if not isinstance(given, dict) or set(given) - set(fields):
        return f"the fields are {', '.join(fields)}"
    for name, rule in fields.items():
        value = given.get(name)
        if value is None:
            if name in rules["required"]:
                return f"{name} is missing"
        elif not isinstance(value, KINDS[rule["type"]]) or value not in rule.get("enum", [value]):
            return f"{name} can't be {value!r}" + (f". One of: {', '.join(rule['enum'])}" if "enum" in rule else "")
    return None


def fits(pattern: str, name: str) -> bool:
    """Does a file's path fit a Glob pattern? ** any folders, * any part of a name, ? one character, {a,b} a or b."""
    signs = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    regex = "".join(signs.get(part) or (f"(?:{'|'.join(map(re.escape, part[1:-1].split(',')))})" if part[0] == "{" and part[1:] else re.escape(part))
                    for part in re.findall(r"\*\*/|\*\*|\{[^{}]*\}|.", pattern, re.S))
    return bool(re.fullmatch(regex, name))


def places(text: str, piece: str) -> int:
    """How often a piece of text is there. Places that overlap count too: with those, "the first one" would be a guess."""
    return sum(text.startswith(piece, at) for at in range(len(text))) if piece else 0


class Toolbox:
    """The tools of one conversation. `names`: the ones that this conversation has."""

    def __init__(self, copy: WorkingCopy, names: tuple[str, ...]):
        self.copy = copy
        self.tools = {tool["name"]: tool for tool in TOOLS if tool["name"] in names}
        self.read: set[str] = set()  # the files that were opened in this conversation

    def call_tool(self, name: str, given: dict) -> dict:
        try:
            if name not in self.tools:
                raise Refused(f"there is no tool {name} here. There are {', '.join(self.tools)}")
            if problem := problem_with(self.tools[name], given):
                raise Refused(f"{name}: {problem}")
            text = getattr(self, name)(**{field: value for field, value in given.items() if value is not None})
            return {"content": [{"type": "text", "text": text}], "isError": False}
        except Refused as reason:
            return {"content": [{"type": "text", "text": str(reason)}], "isError": True}

    def known(self, file_path: str) -> str:
        """./portal/web.py and portal/web.py are one file. What is not in the copy can't be opened."""
        name = posixpath.normpath(file_path)
        if name not in self.copy.files:
            raise Refused(f"no file {file_path}. Paths start in the project's folder, as portal/web.py does")
        return name

    def Grep(self, pattern: str, path: str = ".", glob: str = "", output_mode: str = "files_with_matches") -> str:
        try:
            wanted = re.compile(pattern)
        except re.error as problem:
            raise Refused(f"{pattern!r} is no regular expression: {problem}") from None
        place = posixpath.normpath(path)
        searched = [name for name in self.copy.files if place in (".", name) or name.startswith(place + "/")]
        if not searched:
            raise Refused(f"no file or folder {path}")
        if glob:  # *.py means every folder here, as in the real Grep
            searched = [name for name in searched if fits(glob if "/" in glob else f"**/{glob}", name)]
        # Every line of every searched file that wanted.search() matches, as (file, "file:number:line").
        lines = []
        for name in searched:
            for n, line in enumerate(self.copy.files[name].splitlines(), 1):
                if wanted.search(line):
                    lines.append((name, f"{name}:{n}:{line}"))
        found = [line for _, line in lines] if output_mode == "content" else dict.fromkeys(name for name, _ in lines)
        return "\n".join(found) or "No matches found"

    # Runs when Claude calls Glob: call_tool() above sends the call here, and
    # builtin/portal_desk.py hands that call_tool to run_agent().
    # It stands in for Claude Code's built-in Glob tool.
    # Glob is file path pattern matching: finding files by name or extension patterns, with fits(pattern, name); it opens no file.
    def Glob(self, pattern: str) -> str:
        return "\n".join(name for name in self.copy.files if fits(pattern, name)) or "No files found"

    def Read(self, file_path: str) -> str:
        name = self.known(file_path)
        self.read.add(name)
        return "\n".join(f"{n}\t{line}" for n, line in enumerate(self.copy.files[name].splitlines(), 1)) or "The file is empty."

    def Edit(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> str:
        name = self.known(file_path)
        text = self.copy.files[name]
        # Step 5: When Edit fails due to non-unique text matches, change nothing and name the ways on.
        #
        #   The line that adds the deductible stands in two letters of portal/letters.py: the payout letter, where it is wrong, and the refusal letter, where it is right. An Edit that took the first place it found would be guessing, and here it could spoil the refusal letter.
        #
        #   Good practice: When an Edit fails because its text is there more than once, add the lines around it until it is unique; use replace_all only when every copy should change.
        #   Bad practice: Setting replace_all just to get past the error: every copy changes, so the refusal letter's line, which was right, is changed along with the wrong one.
        #
        #   So Edit changes nothing unless old_string is there exactly once, and its refusal names the ways on, while Edit's NOT FOR adds Read + Write as a fallback: Toolbox.Edit(file_path, old_string, new_string, replace_all) does it.
        # places(text, old_string) counts every place, overlapping ones too, so "the first one" is never a guess.
        found = places(text, old_string)
        # Not there at all: old_string has to be copied from the file with every space.
        if found == 0:
            raise Refused(f"old_string is not in {name}. It has to be the same text, with every space")
        # There more than once, and replace_all not set: Refused says to take more lines along, or to set replace_all.
        if found > 1 and not replace_all:
            raise Refused(f"old_string is in {name} {found} times.\nTake more of the lines around it along, until it is there once.\n"
                          "Or set replace_all, if every place should change.")

        if old_string == new_string:
            raise Refused("old_string and new_string are the same, so nothing would change")

        # Step 6: Use Edit for targeted modifications using unique text matching: one piece, found once.
        #
        #   Taken together with the line above it, the deductible line is there only once, in the payout letter. Only that piece goes to Edit, and nobody resends the rest of the file, so nothing else in it can change by mistake; then Bash runs the tests.
        #
        #   Good practice: Prefer Edit with a short unique piece over rewriting a whole file, so the rest of the file can't change by mistake, and run the tests after it.
        #   Bad practice: Having Claude send back a whole file for a one-line fix: any line it copies wrong changes too, and the change is hard to review.
        #
        #   So the second try sends a longer old_string, and only that piece of the file is swapped: Toolbox.Edit(file_path, old_string, new_string, replace_all) does it.
        # text.replace(old_string, new_string) changes the piece; the checks above allow more than one place only with replace_all.
        self.copy.files[name] = text.replace(old_string, new_string)
        # The answer says how many places were changed, so Claude can see that it was one.
        return f"{name}: {found} place{'s' * (found > 1)} changed"

    def Write(self, file_path: str, content: str) -> str:
        name = posixpath.normpath(file_path)
        folders = {posixpath.dirname(known) for known in self.copy.files}
        if not re.fullmatch(r"(?a:\w[\w. /-]{,150})", name) or name in folders or posixpath.dirname(name) in self.copy.files:
            raise Refused(f"{file_path} can't be a file of this project")
        # Step 7: Use Read to load full file contents followed by Write when Edit cannot find unique anchor text.
        #
        #   forms/claim_slip.txt holds three equal slips, and only the lowest one is for the office. Its last line is there three times, and the shortest text with it that is there only once is 11 of the 15 lines, too long to copy exactly. So Edit can't be given a short anchor that is unique.
        #
        #   Good practice: When no short text is unique, have Claude Read the whole file, then Write it back with the change; Claude Code's Write refuses a file that exists and wasn't read.
        #   Bad practice: Writing over a file without reading it first: Write replaces everything, so every line that isn't in the new content is lost.
        #
        #   Write replaces the whole file, and what isn't in content is gone, so a file that exists may be written only after it was Read in this conversation: Toolbox.Write(file_path, content) holds to that.
        # self.read holds the files opened with Read in this conversation; an unread file would lose its text.
        if name in self.copy.files and name not in self.read:
            raise Refused(f"{name} exists, and it was not opened yet. Read it first, or its text is lost")
        # The whole file becomes content, and it counts as read, so another Write may follow.
        self.copy.files[name] = content
        self.read.add(name)
        return f"{name} written, {len(content.splitlines())} lines"

    def Bash(self, command: str) -> str:
        if command.strip() != TEST_COMMAND:
            raise Refused(f"only {TEST_COMMAND} is allowed here. Grep, Glob and Read look into files")
        passed, printed = run_tests(self.copy.files)
        if not passed:
            raise Refused(f"exit code 1\n{printed}")
        return printed
