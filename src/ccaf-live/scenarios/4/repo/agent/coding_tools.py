"""
Small versions of Claude Code's tools: Grep, Glob, Read, Edit, Write, Bash.

Same names, same main arguments, same rules as the built-in ones.
  - With the Agent SDK you get the real ones (agent/sdk_agent.py).
  - Here you can read what each one does, and why it refuses.
  - They work on a throwaway copy of legacy/depot/ (agent/workspace.py).
"""

from __future__ import annotations

import re

from agent.workspace import ToolError, Workspace

TEST_COMMAND = "python tests.py"


class CodingTools(Workspace):
    """A copy of the code, and the tools that work on it."""

    #   Good practice: have the model search the contents for a word it expects in the code and get back file names only, so a broad search fills little of its context.

    #   Bad practice: asking for every matching line of the whole project at once: the output floods the model's context before it knows which file matters.

    # Grep(): finds the files whose CONTENTS match a regular expression.
    #   def Grep(...)           makes a method with this name; the loop
    #                           runs it when the model asks for Grep
    #   self                    the CodingTools copy it searches
    #   pattern: str            input: the regular expression, "return_fee"
    #   path: str = "."         input: where the search starts; "." when it
    #                           is left out: the whole copy
    #   output_mode: str = ...  input: "files_with_matches" when it is left
    #                           out, or "content" for the matching lines
    #   -> str                  returns the hits as text, one per line
    def Grep(self, pattern: str, path: str = ".", output_mode: str = "files_with_matches") -> str:
        # Step 1:

        # We try re.compile(pattern), which turns the search text into a regular expression.
        try:
            wanted = re.compile(pattern)

        # A broken pattern raises re.error; we raise a ToolError instead, which goes back to the model as the tool's error (`from None` hides the first error).
        except re.error as exc:
            raise ToolError(f"bad pattern: {exc}") from None

        # self.path(path) keeps the search inside the copy and gives the folder or file where it starts.
        start = self.path(path)

        # We start an empty list for the matching lines, as "file:line: text".
        lines = []

        # We start an empty list for the names of the files that match.
        names = []

        # We go through every file of the copy, as self.files() lists them.
        for name in self.files():
            # full is the file's whole path: the copy's folder (self.root) joined with the file's name (`/` joins paths).
            full = self.root / name

            # If start is neither the file itself nor one of its folders (full.parents), the file is outside the search, so we skip it (continue).
            if start not in (full, *full.parents):
                continue

            # We read the file's text from the copy with self.text(name).
            source = self.text(name)

            # We cut the text into its lines with splitlines().
            file_lines = source.splitlines()

            # We start an empty list for this file's matching lines.
            hits = []

            # We go through the file's lines, numbered from 1 by enumerate(file_lines, 1).
            for n, line in enumerate(file_lines, 1):
                # If wanted.search(line) finds the pattern, we keep the line as "file:line: text" without its outer spaces (strip): "shop/pricing.py:13: def return_fee(weight, zone):".
                if wanted.search(line):
                    hits.append(f"{name}:{n}: {line.strip()}")

            # We add the file's matching lines to lines (+= extends the list).
            lines += hits

            # If the file had a match, we add its name to names; a file without one is left out.
            if hits:
                names += [name]

        # With output_mode "content" the answer is the "file:line: text" lines.
        if output_mode == "content":
            found = lines
        else:
            # With the default "files_with_matches" the answer is only the file names, so a broad search fills little of the model's context.
            found = names

        # We return the answer one per line, or "No matches found" when there is none.
        #   "\n".join(found)           the hits, one per line
        #   ... or "No matches found"  that text, when the join gives ""
        return "\n".join(found) or "No matches found"

    #   Good practice: have the model answer "which files exist?" with a name pattern (Glob), so it finds them without opening a single file.

    #   Bad practice: searching contents or reading files to learn whether tests exist: it spends tool calls and context on text, when the answer is in the file names.

    # Glob(): finds the files whose NAMES match a pattern, without opening any.
    #   def Glob(...)  makes a method with this name; the loop runs it when
    #                  the model asks for Glob
    #   self           the CodingTools copy it looks in
    #   pattern: str   input: a name pattern, "**/*test*.py"
    #   -> str         returns the matching names, one per line
    def Glob(self, pattern: str) -> str:
        # Step 2:

        # We start an empty list for the names that match.
        names = []

        # self.root.glob(pattern) finds the paths in the copy that match the pattern; we go through them one at a time.
        for p in self.root.glob(pattern):
            # If the path is a file (is_file) and not inside a __pycache__ folder, we keep its name.
            if p.is_file() and "__pycache__" not in p.parts:
                # relative_to(self.root) gives the path from the copy's folder.
                inside = p.relative_to(self.root)

                # as_posix() writes it with / between folders, and we add it to names: "tests.py".
                names.append(inside.as_posix())

        # sorted() puts the names in order, so every run lists them the same way.
        hits = sorted(names)

        # We return the names one per line, or "No files found" when the list is empty.
        #   "\n".join(hits)          the names, one per line
        #   ... or "No files found"  that text, when the join gives ""
        return "\n".join(hits) or "No files found"

    #   Good practice: have the model Read only the file a search pointed to; every file it reads stays in its limited context, and a fuller context costs more and can make it miss details.

    #   Bad practice: reading every file of the project up front: the context fills with code that has nothing to do with the bug.

    # Read(): gives one whole file, with a line number in front of each line.
    #   def Read(...)   makes a method with this name; the loop runs it when
    #                   the model asks for Read
    #   self            the CodingTools copy it reads from
    #   file_path: str  input: the file, "shop/pricing.py"
    #   -> str          returns the file's lines, each with its number
    def Read(self, file_path: str) -> str:
        # Step 3:

        # We read the file from the copy with self.text(file_path).
        source = self.text(file_path)

        # We cut the text into its lines with splitlines().
        file_lines = source.splitlines()

        # We return the lines one under another, each with its number and a tab in front: "6\tdef shipping_fee(weight, zone):".
        #   enumerate(file_lines, 1)  numbers the lines from 1
        #   f"{n}\t{line}" for ...    one text per line: number, tab, line
        #   "\n".join(...)            puts them one under another
        return "\n".join(f"{n}\t{line}" for n, line in enumerate(file_lines, 1))

    # Edit(): swaps one exact piece of text in a file for another.
    #   def Edit(...)              makes a method with this name; the loop
    #                              runs it when the model asks for Edit
    #   self                       the CodingTools copy it changes
    #   file_path: str             input: the file, "shop/pricing.py"
    #   old_string: str            input: the text to find, "fee += 9"; it
    #                              must occur once, unless replace_all
    #   new_string: str            input: the text to put there, "fee += 4"
    #   replace_all: bool = False  input: True changes every match; False
    #                              when it is left out
    #   -> str                     returns a line that says how many places
    #                              changed
    def Edit(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> str:
        # We read the whole file with self.text(file_path).
        body = self.text(file_path)

        # If old_string has text, body.count(old_string) counts how often it occurs in the file.
        if old_string:
            count = body.count(old_string)
        else:
            # An empty old_string counts as 0 matches: "" would match between every two letters, so the check below refuses it.
            count = 0

        # If the old text is not in the file at all, we raise a ToolError that says so.
        if count == 0:
            raise ToolError("old_string was not found in the file")

        #   Good practice: make your own edit tools refuse an ambiguous match and say in the error how to fix the call, because the model reads the error and can retry correctly.

        #   Bad practice: an edit tool that guesses which match was meant, or changes them all: "fee += 9" is also in shipping_fee, which was right, so normal shipping would break.

        # Step 4:

        # If the old text occurs more than once and replace_all is not set, we raise a ToolError that says how many matches there are and how to fix the call.
        if count > 1 and not replace_all:
            raise ToolError(f"{count} matches of old_string, and replace_all is false.\n"
                            "Add surrounding lines so it matches once,\nor set replace_all to change every match.")

        #   Good practice: retry an edit that matched twice with nearby lines that occur only once; rewrite the whole file only when no unique text exists.

        #   Bad practice: jumping to Write for a small change: rewriting the whole file risks losing or changing lines the model never meant to touch.

        # Step 5:

        # body.replace(old_string, new_string) swaps the text, and write_text() saves the new text in the file that self.path(file_path) finds in the copy.
        #   self.path(file_path)    the file in the copy
        #   body.replace(old, new)  the text with every match swapped
        #   .write_text(..., ...)   saves that text in the file
        self.path(file_path).write_text(body.replace(old_string, new_string), encoding="utf-8")

        # We report the file and how many places changed (count).
        return f"{file_path} updated, places changed: {count}"

    def Write(self, file_path: str, content: str) -> str:
        """Create a file, or replace ALL of an existing one."""
        path = self.path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return f"{file_path} written"

    #   Good practice: end every coding task by having the model run the tests, because a successful edit only proves the file changed, not that the fix works.

    #   Bad practice: taking the model's "fixed" at its word with no test run: the edit may change the wrong price or break another one, and nobody sees it.

    # Bash(): runs one allowed command, the tests; a real agent needs Bash to run things, this one only the tests.
    #   def Bash(...)  makes a method with this name; the loop runs it when
    #                  the model asks for Bash
    #   self           the CodingTools copy the tests run on
    #   command: str   input: the command, "python tests.py"
    #   -> str         returns the tests' output
    def Bash(self, command: str) -> str:
        # Step 6:

        # If the command, without spaces around it (strip), is not TEST_COMMAND, we refuse it with a ToolError.
        if command.strip() != TEST_COMMAND:
            raise ToolError(f"only `{TEST_COMMAND}` is allowed here")

        # self.run_tests() runs Depot's tests.py on the copy and gives back the exit code and the output.
        #   code, output = ...  fills two names from the pair it returns
        code, output = self.run_tests()

        # A failing test gives an exit code other than 0, so we raise a ToolError with the code and the output, and the model gets it as an error result.
        if code:
            raise ToolError(f"exit code {code}\n{output}")

        # All tests passed, so we return their output.
        return output

    def toolbox(self, *names: str) -> tuple[list[dict], dict]:
        """The tools one agent gets, and no others: their definitions for Claude, and the functions that run them."""
        return [DEFINITIONS[name] for name in names], {name: getattr(self, name) for name in names}


def schema(name: str, description: str, required: dict, optional: dict | None = None) -> dict:
    """One tool definition for the Messages API."""
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": {**required, **(optional or {})},
                             "required": list(required), "additionalProperties": False}}


STR = {"type": "string"}
DEFINITIONS = {
    "Grep": schema("Grep", "Search file CONTENTS with a regular expression. Returns file names, or file:line: text "
                           "with output_mode 'content'. Use Glob to find files by name.",
                   {"pattern": STR},
                   {"path": STR, "output_mode": {"type": "string", "enum": ["files_with_matches", "content"]}}),
    "Glob": schema("Glob", "Find files by NAME pattern, e.g. **/*.py. Does not look inside files; use Grep for that.",
                   {"pattern": STR}),
    "Read": schema("Read", "Read one whole file. Find the right file with Grep or Glob first.", {"file_path": STR}),
    "Edit": schema("Edit", "Replace an exact piece of text in a file. old_string must occur exactly once, unless "
                           "replace_all is true, which changes every match.",
                   {"file_path": STR, "old_string": STR, "new_string": STR}, {"replace_all": {"type": "boolean"}}),
    "Write": schema("Write", "Create a file, or replace the whole content of an existing one. To change part of a "
                             "file, try Edit first.",
                    {"file_path": STR, "content": STR}),
    "Bash": schema("Bash", f"Run a command. Only `{TEST_COMMAND}` is allowed.", {"command": STR}),
}
