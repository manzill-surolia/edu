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

    def Grep(self, pattern: str, path: str = ".", output_mode: str = "files_with_matches") -> str:
        """Which file CONTENTS match a regular expression?"""
        # Step 1: Use Grep for content search when you know a word of the code but not the file it is in.
        #
        #   The bug report is about returns, so the agent can guess a word in the code, return_fee, but not which of Depot's files holds it. Of the built-in tools (Read, Write, Bash, Grep, Glob), Grep is the one made to look inside every file for a word like that.
        #
        #   Good practice: have Claude search the contents for a word it expects in the code and get back file names only, so a broad search fills little of its context.
        #   Bad practice: asking for every matching line of the whole project at once: the output floods Claude's context before it knows which file matters.
        #
        #   So the agent's first call is a search of the contents, and it gets back only the names of the files that match, which keeps a broad search cheap: Grep(pattern, path, output_mode).
        try:
            # re.compile(pattern) turns the search into a regular expression; a broken one goes back to Claude as a ToolError.
            wanted = re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"bad pattern: {exc}") from None
        # self.path(path) keeps the search inside the copy, and self.files() lists every file in it.
        start, lines, names = self.path(path), [], []
        for name in self.files():
            full = self.root / name
            if start not in (full, *full.parents):
                continue
            hits = [f"{name}:{n}: {line.strip()}" for n, line in enumerate(self.text(name).splitlines(), 1)
                    if wanted.search(line)]
            lines += hits
            names += [name] if hits else []
        # With the default output_mode "files_with_matches" only the names come back; "content" gives file:line: text.
        return "\n".join(lines if output_mode == "content" else names) or "No matches found"

    def Glob(self, pattern: str) -> str:
        """Which file NAMES match?"""
        # Step 2: Use Glob for file path pattern matching, to find files by their name, not by what is in them.
        #
        #   Before changing anything, the developer wants to know if Depot has tests at all. "Is there a test file?" is a question about names, like **/*test*.py, and the answer is in the folder list, not inside any file.
        #
        #   Good practice: have Claude answer "which files exist?" with a name pattern (Glob), so it finds them without opening a single file.
        #   Bad practice: searching contents or reading files to learn whether tests exist: it spends tool calls and context on text, when the answer is in the file names.
        #
        #   So the agent asks for a name pattern, and the tool matches paths without ever opening a file: Glob(pattern).
        # self.root.glob(pattern) matches the paths of the copy; only files count, and __pycache__ folders are left out.
        hits = sorted(p.relative_to(self.root).as_posix() for p in self.root.glob(pattern)
                      if p.is_file() and "__pycache__" not in p.parts)
        return "\n".join(hits) or "No files found"

    def Read(self, file_path: str) -> str:
        """One whole file, with line numbers."""
        # Step 3: Use Read to load full file contents of the one file that matters, not every file of the project.
        #
        #   Grep said return_fee is in shop/pricing.py, but an edit needs the exact text and the lines around it. A list of file names can't show those, and reading all of Depot would only fill the context.
        #
        #   Good practice: have Claude Read only the file a search pointed to; every file it reads stays in its limited context, and a fuller context costs more and can make it miss details.
        #   Bad practice: reading every file of the project up front: the context fills with code that has nothing to do with the bug.
        #
        #   So the agent opens just that one file and sees every line of it, numbered: Read(file_path).
        # self.text(file_path) reads the file from the copy, and each line gets its number and a tab in front, as Claude Code's Read shows it.
        return "\n".join(f"{n}\t{line}" for n, line in enumerate(self.text(file_path).splitlines(), 1))

    def Edit(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> str:
        """Swap one exact piece of text. It must occur once."""
        body = self.text(file_path)
        count = body.count(old_string) if old_string else 0
        if count == 0:
            raise ToolError("old_string was not found in the file")

        # Step 4: When Edit fails due to non-unique text matches, change nothing and say how to make the text unique.
        #
        #   The agent asks to change "fee += 9" to "fee += 4", but that text is in two functions, shipping_fee and return_fee. Edit won't guess which one was meant, because only the return price is wrong.
        #
        #   Good practice: make your own edit tools refuse an ambiguous match and say in the error how to fix the call, because Claude reads the error and can retry correctly.
        #   Bad practice: an edit tool that guesses which match was meant, or changes them all: "fee += 9" is also in shipping_fee, which was right, so normal shipping would break.
        #
        #   So the edit is refused with the reason and the two ways out: add surrounding lines, or set replace_all. Edit(file_path, old_string, new_string, replace_all) does it.
        # If body.count(old_string) found more than one match and replace_all is false, a ToolError goes back to Claude as an error result, and the file stays as it was.
        if count > 1 and not replace_all:
            raise ToolError(f"{count} matches of old_string, and replace_all is false.\n"
                            "Add surrounding lines so it matches once,\nor set replace_all to change every match.")

        # Step 5: Use Edit for targeted modifications using unique text matching: retry with the lines above the change.
        #
        #   Only return_fee should change, not the normal shipping price. Its line "fee = ZONES[zone] / 2" is found nowhere else, so with that line in front, the text matches exactly once.
        #
        #   Good practice: retry an edit that matched twice with nearby lines that occur only once; rewrite the whole file only when no unique text exists.
        #   Bad practice: jumping to Write for a small change: rewriting the whole file risks losing or changing lines Claude never meant to touch.
        #
        #   So the agent retries with a longer old_string; if no unique text existed, it would use Read to load full file contents followed by Write, the fallback: Edit(file_path, old_string, new_string).
        # Here count is 1, so body.replace(old_string, new_string) changes just that place (with replace_all, every match) and writes the file back to the copy.
        self.path(file_path).write_text(body.replace(old_string, new_string), encoding="utf-8")
        return f"{file_path} updated, places changed: {count}"

    def Write(self, file_path: str, content: str) -> str:
        """Create a file, or replace ALL of an existing one."""
        path = self.path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return f"{file_path} written"

    def Bash(self, command: str) -> str:
        """Run one allowed command. A real agent needs Bash to run things; this one needs only the tests."""
        # Step 6: Select and apply built-in tools: Bash runs Depot's tests, to show that the fix works.
        #
        #   The edit went through, but that only proves the file changed. Grep, Glob, Read, Edit and Write can't run code, so only Bash can show that heavy returns now cost 4 extra and nothing else broke.
        #
        #   Good practice: end every coding task by having Claude run the tests, because a successful edit only proves the file changed, not that the fix works.
        #   Bad practice: taking Claude's "fixed" at its word with no test run: the edit may change the wrong price or break another one, and nobody sees it.
        #
        #   So the agent finishes with one command, python tests.py, on the copy: Bash(command).
        # This small Bash allows only TEST_COMMAND; any other command is refused with a ToolError.
        if command.strip() != TEST_COMMAND:
            raise ToolError(f"only `{TEST_COMMAND}` is allowed here")
        # self.run_tests() runs Depot's tests.py on the copy; a failing test turns into an error result for Claude.
        code, output = self.run_tests()
        if code:
            raise ToolError(f"exit code {code}\n{output}")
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
