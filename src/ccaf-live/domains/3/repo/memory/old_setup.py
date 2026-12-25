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


# with_import_from_home(): the first repair, an import from a home folder.
#   def with_import_from_home()  a function that needs no input
#   -> tuple[dict, dict]         returns two dicts: the repository's files,
#                                and each person's home files
def with_import_from_home() -> tuple[dict, dict]:
    # We take Nadia's file apart: her own habit, then the React standards.
    #   HOMES["nadia"][...]         the text of Nadia's ~/.claude/CLAUDE.md
    #   .splitlines(keepends=True)  its lines, each with its line break
    #   taste, *react = ...         taste gets the first line,
    #                               react a list of the other three
    taste, *react = HOMES["nadia"]["~/.claude/CLAUDE.md"].splitlines(keepends=True)

    #   Good practice: import only files that are in the repository from a shared CLAUDE.md, because ~ is each reader's own home folder, not the author's.

    #   Bad practice: adding @~/.claude/... to the shared CLAUDE.md: it works on your laptop and leads nowhere on a teammate's, so their Claude Code never gets those standards.

    # Step 4:

    # The shared CLAUDE.md gets a line that imports a file in a home folder.
    #   REPO | {"CLAUDE.md": ...}    a copy of REPO with this file replaced
    #   REPO["CLAUDE.md"] + "..."    the old text, with the import after it
    #   @~/.claude/react-testing.md  the import; ~ is the reader's own home
    repo = REPO | {"CLAUDE.md": REPO["CLAUDE.md"] + "\n@~/.claude/react-testing.md\n"}

    # Only Nadia's home folder gets the new file; no other laptop has it.
    #   HOMES | {"nadia": {...}}      a copy of HOMES with Nadia's replaced
    #   "~/.claude/CLAUDE.md": taste  her file keeps only her own habit
    #   "".join(react)                the three React lines as one text
    homes = HOMES | {"nadia": {"~/.claude/CLAUDE.md": taste, "~/.claude/react-testing.md": "".join(react)}}

    # We return both dicts: the repository's files and the home folders.
    return repo, homes
