<!--
Which CLAUDE.md file holds which instruction, and in what order they load.

  - Managed policy, user, project, local and subdirectory files.
  - @imports pull another file in at the point of the import.
  - The more specific file wins over the more general one.

Run:
  Reference folder. Run /memory inside Claude Code to see which files
  are loaded.
-->

# 03-claude-md-hierarchy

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
  PRECEDENCE in one sentence: more specific beats more general
  (local > project > user), managed policy is always present, and guidance is not
  enforcement: a rule that must hold needs a permission rule or hook as well
  (see ../04-path-rules/ and ../09-hooks/).
-->
