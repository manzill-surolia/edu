"""
The set-up before: the same standards, in four kinds of places.

Kept to compare with this project's files; no Claude Code session reads it.
  - REPO is what the repository had.
  - HOMES is what two developers had on their own laptops.
  - The tests hold what each part does wrong.
"""

from __future__ import annotations

REPO = {
    # WRONG: the one file that reaches everybody is too vague to check.
    #   - No test or handler could be held against what it says.
    "CLAUDE.md": """\
# Quillgate Books

- Use modern Python and TypeScript.
- Write clear code.
- Run the tests before you commit.
""",
    # WRONG: three parts of one topic in three folders.
    #   - A handler gets two of the four API standards.
    #   - A new folder such as src/api/webhooks/ starts with none.
    "src/api/handlers/CLAUDE.md": """\
- Return an `ErrorReply` for an expected error.
- Test the error paths too, with pytest.
""",
    "src/api/middleware/CLAUDE.md": "- Handlers are async, and nothing in them blocks.\n",
    "src/api/clients/CLAUDE.md": "- Pass repositories and clients in as arguments.\n",
    # WRONG: the first line is for people who write handlers,
    # and they never open this folder.
    "src/database/CLAUDE.md": """\
- Every query is in a repository class, never in a handler.
- Changes that belong together run in one transaction.
""",
}

HOMES = {
    # WRONG: a team standard in one person's home folder.
    #   - It works on her laptop, so she notices nothing.
    "nadia": {"~/.claude/CLAUDE.md": """\
- Explain a change in two sentences at most.
- Put every `jest.mock()` at the top of the test file.
- Test what a customer sees and does, not a component's state.
- Find elements by role or text, not by test id.
"""},
    "ines": {"~/.claude/CLAUDE.md": "- Show me the plan before you change more than three files.\n"},
}


def with_import_from_home() -> tuple[dict, dict]:
    """The first repair. Nadia moves her React standards to a file of their own, and the shared CLAUDE.md imports it."""
    taste, *react = HOMES["nadia"]["~/.claude/CLAUDE.md"].splitlines(keepends=True)
    # Step 4: Don't import from ~ in the shared CLAUDE.md: the file stays user-level rather than project-level configuration.
    #
    #   Nadia's first repair moves her three React standards into ~/.claude/react-testing.md, and the shared CLAUDE.md gets the line @~/.claude/react-testing.md. The line is in git, but ~ is the home folder of whoever starts claude, not of the person who wrote it: on Nadia's laptop the import finds her file, on Sam's it leads to nothing. (Claude Code also asks before it follows an import out of a project.)
    #
    #   Good practice: import only files that are in the repository from a shared CLAUDE.md, because ~ is each reader's own home folder, not the author's.
    #   Bad practice: adding @~/.claude/... to the shared CLAUDE.md: it works on your laptop and leads nowhere on a teammate's, so their Claude never gets those standards.
    #
    #   There is no fix in this step: it shows a repair that doesn't work, and Steps 5 to 7 put each standard in a file in git instead. with_import_from_home() builds this set-up, and the run starts a session on it for Nadia and for Sam.
    # The shared CLAUDE.md, which is in git for everybody, gets the import line at its end.
    repo = REPO | {"CLAUDE.md": REPO["CLAUDE.md"] + "\n@~/.claude/react-testing.md\n"}
    # Only Nadia's home folder gets the new file, so on every other laptop the import names a file that isn't there.
    homes = HOMES | {"nadia": {"~/.claude/CLAUDE.md": taste, "~/.claude/react-testing.md": "".join(react)}}
    return repo, homes
