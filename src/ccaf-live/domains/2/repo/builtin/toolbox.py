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

    # Glob(): does file path pattern matching, finding files by name or extension patterns, and opens no file.
    #   def Glob(...)  makes a function with this name. It stands in for
    #                  Claude Code's built-in Glob tool: when the model
    #                  calls Glob, call_tool() above sends the call here
    #                  (builtin/portal_desk.py hands that call_tool to
    #                  run_agent())
    #   self           the Toolbox object it works on
    #   pattern: str   input: the pattern, "**/*.py"
    #   -> str         returns a text: one path on each line
    def Glob(self, pattern: str) -> str:
        # The paths that fit the pattern, one under the other, or "No files found".
        #   for name in ...files    goes through every path in the copy
        #   if fits(pattern, name)  keeps a path when it fits the pattern;
        #                           fits() tests the name and opens no file
        #   "\n".join(...)          one text: the kept paths, a line each
        #   or "No files found"     this text instead, when no path was kept
        return "\n".join(name for name in self.copy.files if fits(pattern, name)) or "No files found"

    def Read(self, file_path: str) -> str:
        name = self.known(file_path)
        self.read.add(name)
        return "\n".join(f"{n}\t{line}" for n, line in enumerate(self.copy.files[name].splitlines(), 1)) or "The file is empty."

    # Edit(): swaps one piece of a file's text for another.
    #   def Edit(...)              makes a function with this name
    #   self                       the Toolbox object it works on
    #   file_path: str             input: the file, "portal/letters.py"
    #   old_string: str            input: the text that is in the file now
    #   new_string: str            input: the text to put in its place
    #   replace_all: bool = False  input: True to change every place;
    #                              False when the call leaves it out
    #   -> str                     returns a text: how many places changed
    def Edit(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> str:
        # We check the path with known(), which refuses a file that is not in the copy, and keep its tidied name.
        name = self.known(file_path)

        # We take the file's whole text from the working copy (self.copy.files).
        text = self.copy.files[name]

        #   Good practice: When an Edit fails because its text is there more than once, add the lines around it until it is unique; use replace_all only when every copy should change.

        #   Bad practice: Setting replace_all just to get past the error: every copy changes, so the refusal letter's line, which was right, is changed along with the wrong one.

        # Step 5:

        # We count with places() how often old_string is in the text; places that overlap count too.
        found = places(text, old_string)

        # If old_string is not there at all (found == 0), we refuse with Refused: it has to be copied from the file with every space.
        if found == 0:
            raise Refused(f"old_string is not in {name}. It has to be the same text, with every space")

        # If it is there more than once and replace_all is not set, Refused says to take more lines along, or to set replace_all.
        #   found > 1            the text is there twice or more
        #   and not replace_all  and the call didn't ask for every place
        #   f"..." "..."         two texts side by side: Python joins them
        #   {name} {found}       filled with values: "portal/letters.py 2"
        #   \n                   a line break: the reason has three lines
        if found > 1 and not replace_all:
            raise Refused(f"old_string is in {name} {found} times.\nTake more of the lines around it along, until it is there once.\n"
                          "Or set replace_all, if every place should change.")

        # If old_string and new_string are the same, we refuse, because nothing would change.
        if old_string == new_string:
            raise Refused("old_string and new_string are the same, so nothing would change")

        #   Good practice: Prefer Edit with a short unique piece over rewriting a whole file, so the rest of the file can't change by mistake, and run the tests after it.

        #   Bad practice: Having the model send back a whole file for a one-line fix: any line it copies wrong changes too, and the change is hard to review.

        # Step 6:

        # We swap the old text for the new one with replace(); the checks above made sure it is there only once, unless replace_all is set.
        self.copy.files[name] = text.replace(old_string, new_string)

        # We return how many places changed, so the model can see it was one.
        #   f"..."                 a text; each { } is filled with a value
        #   {name}: {found} place  "portal/letters.py: 1 place"
        #   's' * (found > 1)      adds "s" only for more than one place
        return f"{name}: {found} place{'s' * (found > 1)} changed"

    # Write(): creates a file, or replaces everything in one.
    #   def Write(...)  makes a function with this name
    #   self            the Toolbox object it works on
    #   file_path: str  input: the file, "forms/claim_slip.txt"
    #   content: str    input: the whole text that the file gets
    #   -> str          returns a text: the file and its number of lines
    def Write(self, file_path: str, content: str) -> str:
        # We tidy the path with posixpath.normpath(), so ./portal/web.py and portal/web.py become one name.
        name = posixpath.normpath(file_path)

        # We collect the folder of every file in the copy, each folder once.
        #   {... for ...}             a short for loop in braces makes a set
        #   for known in ...files     goes through the paths in the copy
        #   posixpath.dirname(known)  the folder of a path: "portal" for
        #                             "portal/web.py"
        folders = {posixpath.dirname(known) for known in self.copy.files}

        # If the name can't be a file of the project, we refuse: three tests, and one that is true is enough.
        #   re.fullmatch(r"...", name)  does the whole name fit the pattern?
        #   (?a: ... )                  only a-z and A-Z count as letters
        #   \w                          first a letter, a digit or _
        #   [\w. /-]{,150}              then at most 150 of those, dots,
        #                               spaces, / or -
        #   not re.fullmatch(...)       test 1: the name doesn't fit
        #   or name in folders          test 2: the name is a folder
        #   or ...dirname(name) in ...  test 3: its folder is a file
        #   raise Refused(...)          stops here: the model gets this text
        #                               back as an error
        if not re.fullmatch(r"(?a:\w[\w. /-]{,150})", name) or name in folders or posixpath.dirname(name) in self.copy.files:
            raise Refused(f"{file_path} can't be a file of this project")

        #   Good practice: When no short text is unique, have the model Read the whole file, then Write it back with the change; Claude Code's Write refuses a file that exists and wasn't read.

        #   Bad practice: Writing over a file without reading it first: Write replaces everything, so every line that isn't in the new content is lost.

        # Step 7:

        # If the file exists but was not opened with Read yet (it is not in self.read), we refuse, because its text would be lost.
        if name in self.copy.files and name not in self.read:
            raise Refused(f"{name} exists, and it was not opened yet. Read it first, or its text is lost")

        # We make content the whole file in the working copy.
        self.copy.files[name] = content

        # We add the name to self.read, so the file counts as read and another Write may follow.
        self.read.add(name)

        # We return the file's name and how many lines it has now.
        #   content.splitlines()  the text as a list of its lines
        #   len(...)              how many lines that is: 15
        #   f"..."                "forms/claim_slip.txt written, 15 lines"
        return f"{name} written, {len(content.splitlines())} lines"

    def Bash(self, command: str) -> str:
        if command.strip() != TEST_COMMAND:
            raise Refused(f"only {TEST_COMMAND} is allowed here. Grep, Glob and Read look into files")
        passed, printed = run_tests(self.copy.files)
        if not passed:
            raise Refused(f"exit code 1\n{printed}")
        return printed
