"""
D3.1 · The set-up before: the same standards, in four kinds of places

It is kept to compare with the files of this project, and the tests hold what each part does wrong. No session of
Claude Code reads it. REPO is what the repository had, HOMES what two of the developers had on their own laptops.
"""

from __future__ import annotations

REPO = {
    # WRONG: the one file that reaches everybody says nothing that a test or a handler could be checked against.
    "CLAUDE.md": """\
# Quillgate Books

- Use modern Python and TypeScript.
- Write clear code.
- Run the tests before you commit.
""",
    # WRONG: three parts of one topic in three folders. A handler gets two of the four API standards, and a new folder
    # such as src/api/webhooks/ starts with none.
    "src/api/handlers/CLAUDE.md": """\
- Return an `ErrorReply` for an expected error.
- Test the error paths too, with pytest.
""",
    "src/api/middleware/CLAUDE.md": "- Handlers are async, and nothing in them blocks.\n",
    "src/api/clients/CLAUDE.md": "- Pass repositories and clients in as arguments.\n",
    # WRONG: the first line is meant for people who write handlers, and they never open this folder.
    "src/database/CLAUDE.md": """\
- Every query is in a repository class, never in a handler.
- Changes that belong together run in one transaction.
""",
}

HOMES = {
    # WRONG: a team standard in one person's home folder. It works on her laptop, so she notices nothing.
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
    # Step 4: WRONG: the line is in git, but ~ is the home folder of whoever starts claude. On Nadia's laptop it leads
    # to her file, on any other one to nothing. (Claude Code also asks before it follows an import out of a project.)
    repo = REPO | {"CLAUDE.md": REPO["CLAUDE.md"] + "\n@~/.claude/react-testing.md\n"}
    homes = HOMES | {"nadia": {"~/.claude/CLAUDE.md": taste, "~/.claude/react-testing.md": "".join(react)}}
    return repo, homes
