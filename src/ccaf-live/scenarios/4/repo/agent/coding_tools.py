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
        # Step 1: Search file contents with Grep when you know a word, not a file.
        #   Why: a word in the code is a content search, not a name search.
        #   - By default it returns only file names,
        #     which keeps a broad search cheap.
        try:
            wanted = re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"bad pattern: {exc}") from None
        start, lines, names = self.path(path), [], []
        for name in self.files():
            full = self.root / name
            if start not in (full, *full.parents):
                continue
            hits = [f"{name}:{n}: {line.strip()}" for n, line in enumerate(self.text(name).splitlines(), 1)
                    if wanted.search(line)]
            lines += hits
            names += [name] if hits else []
        return "\n".join(lines if output_mode == "content" else names) or "No matches found"

    def Glob(self, pattern: str) -> str:
        """Which file NAMES match?"""
        # Step 2: Match file names with Glob.
        #   Why: "Is there a test file?" is a question about names.
        #   - Glob never opens a file.
        hits = sorted(p.relative_to(self.root).as_posix() for p in self.root.glob(pattern)
                      if p.is_file() and "__pycache__" not in p.parts)
        return "\n".join(hits) or "No files found"

    def Read(self, file_path: str) -> str:
        """One whole file, with line numbers."""
        # Step 3: Read the one file that matters, not all ten.
        #   Why: an edit needs the exact text and the lines around it.
        #   - A list of matching lines doesn't show those.
        return "\n".join(f"{n}\t{line}" for n, line in enumerate(self.text(file_path).splitlines(), 1))

    def Edit(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> str:
        """Swap one exact piece of text. It must occur once."""
        body = self.text(file_path)
        count = body.count(old_string) if old_string else 0
        if count == 0:
            raise ToolError("old_string was not found in the file")

        # Step 4: Refuse an edit whose text matches more than once.
        #   Why: Edit won't guess which match you meant, so it changes nothing.
        #   - "fee += 9" is in two functions: too short to be unique.
        #   - Of the two ways out it names, only the first is right here.
        #   - Read + Write is another way out: it needs no unique text.
        if count > 1 and not replace_all:
            raise ToolError(f"{count} matches of old_string, and replace_all is false.\n"
                            "Add surrounding lines so it matches once,\nor set replace_all to change every match.")

        # Step 5: Retry the edit with the lines above it, so it matches once.
        #   Why: only return_fee should change, not the normal shipping price.
        #   - "/ 2" occurs only in return_fee.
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
        # Step 6: Run the tests with Bash.
        #   Why: no other tool here can tell you that the fix works.
        if command.strip() != TEST_COMMAND:
            raise ToolError(f"only `{TEST_COMMAND}` is allowed here")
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
