<!--
Topic 2.3 · User, project, and team-level CLAUDE.md — hierarchy and precedence
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - The scopes: managed policy (organisation), user (~/.claude/CLAUDE.md), project
    (./CLAUDE.md or ./.claude/CLAUDE.md, committed), local (./CLAUDE.local.md, personal,
    gitignored), and subdirectory CLAUDE.md files.
  - Which file a given instruction belongs in (who owns it, who should see it).
  - That all files that apply are loaded together; on a conflict the more specific,
    later-loaded file wins in practice, and managed policy cannot be excluded.
  - @path imports to split a long CLAUDE.md into modules.
  - Subdirectory CLAUDE.md files load on demand, when Claude reads files in that folder.

KEY IDEAS
  - Files are concatenated, not merged key by key. Nothing "overrides" in the sense of
    deleting another file's text; conflicting text confuses the model, so avoid it.
    When text does conflict, the more specific scope (and the one read later) is the one
    the model is told to prefer.
  - Upward: Claude Code walks from the working directory up to the root and loads every
    CLAUDE.md / CLAUDE.local.md it finds. Downward: files below the working directory are
    loaded only when Claude reads something in that subtree.
  - Distractor: "Put your personal editor preferences in ./CLAUDE.md." Wrong: that file is
    committed and every teammate gets them. Use ~/.claude/CLAUDE.md or CLAUDE.local.md.
  - Distractor: "Put a company-wide security rule in every repo's CLAUDE.md." Better:
    managed policy CLAUDE.md, plus a managed permission rule if it must be enforced.

RUN
  Reference folder. Run /memory inside Claude Code to see which files are loaded.
-->

# 03-claude-md-hierarchy · Topic 2.3

```
managed-policy/CLAUDE.md     -> /etc/claude-code/CLAUDE.md (Linux), deployed by IT
user-level/CLAUDE.md         -> ~/.claude/CLAUDE.md, you only, every project
project/CLAUDE.md            -> ./CLAUDE.md, the team, committed to git
project/CLAUDE.local.md      -> ./CLAUDE.local.md, you only, this project, gitignored
project/api/CLAUDE.md        -> loaded when Claude works on files under api/
project/docs/testing.md      -> pulled into project/CLAUDE.md with @docs/testing.md
```

<!--
  LOAD ORDER at session start (all of these are read and concatenated):
    1. managed policy     organisation-wide, cannot be excluded by users
    2. user               ~/.claude/CLAUDE.md
    3. project            every CLAUDE.md from the filesystem root down to the cwd
    4. local              CLAUDE.local.md next to the project file
  ON DEMAND:
    5. subdirectory       api/CLAUDE.md when a file in api/ is read
  IMPORTS:
    @docs/testing.md inside any CLAUDE.md pulls that file in at the same point
    (relative to the importing file; ~/ paths work; imports can nest a few levels).
-->

## Which file gets the instruction?

| Instruction | File | Why |
| --- | --- | --- |
| "Never paste customer data into prompts" | managed policy | Applies to every repo on every machine |
| "Answer me in British English" | user-level | Personal, every project |
| "Run `npm test` before you commit" | project | Every teammate needs it; reviewed in PRs |
| "My local DB runs on port 5433" | CLAUDE.local.md | True only on your machine |
| "Handlers validate input with zod" | project/api/CLAUDE.md | Only matters when editing the API |

<!--
  PRECEDENCE in one sentence for the exam: more specific beats more general
  (local > project > user), managed policy is always present, and guidance is not
  enforcement: a rule that must hold needs a permission rule or hook as well
  (topics 2.4 and 2.9).
-->
