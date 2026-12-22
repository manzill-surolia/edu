<!--
Topic 2.4 · Path-specific rules, subdirectory config, and file exclusion
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - .claude/rules/*.md files with a `paths:` glob list load only when Claude reads a
    matching file; rules without `paths:` load at start-up like CLAUDE.md.
  - Subdirectory CLAUDE.md files as the other way to scope instructions to a folder.
  - File exclusion: there is NO .claudeignore. Keep files away from Claude with
    permissions.deny Read(...) rules in settings.json.
  - Choosing between the three: folder-shaped conventions -> subdirectory CLAUDE.md;
    file-type-shaped conventions spread across folders -> path-scoped rule;
    "must never be read" -> deny rule.

KEY IDEAS
  - Rules and CLAUDE.md are guidance; a deny rule is enforcement. Secrets need the deny rule.
  - Path-scoped rules save context: test conventions cost nothing in a session that
    never opens a test file.
  - A glob can cover file types anywhere in the tree (`**/*.test.ts`), which a
    subdirectory CLAUDE.md cannot do.
  - Distractor: "Create a .claudeignore listing .env." There is no such file. The course
    description mentions it, but lecture 3B.04 clarifies: use Read deny rules.
  - Distractor: ".gitignore keeps files away from Claude." It does not block Read; a
    deny rule does.

RUN
  Reference folder. Inside Claude Code, /permissions shows the effective rules and
  /memory shows which CLAUDE.md and rule files are loaded.
-->

# 04-path-rules · Topic 2.4

```
04-path-rules/
  .claude/
    settings.json         Read deny rules: the real "ignore file"
    rules/
      api.md              paths: src/api/**  -> loads when an API file is read
      tests.md            paths: **/*.test.ts -> loads when any test file is read
  frontend/
    CLAUDE.md             subdirectory config: loads when a file in frontend/ is read
```

> Heads-up: the course description mentions `.claudeignore`, but lecture 3B.04 clarifies
> there is no `.claudeignore`. Exclusion is done with Read deny rules in `settings.json`.

<!--
  .claude/settings.json in this folder, explained (JSON cannot hold comments):

  "deny": [
    "Read(./.env)",            the project's .env file
    "Read(./.env.*)",          .env.local, .env.production, ...
    "Read(./secrets/**)",      everything under secrets/
    "Read(**/*.pem)",          private keys anywhere in the tree
    "Read(~/.aws/**)",         cloud credentials in your home folder
    "Edit(./migrations/applied/**)"   history that must never be rewritten
  ]
  "allow": [ "Read(./.env.example)" ]   the template is safe to read

  Deny beats allow, so an allow rule cannot re-open a denied path. Deny rules apply in
  every permission mode, bypassPermissions included. For a stronger boundary that also
  covers Bash (e.g. `cat .env`), enable the sandbox with filesystem.denyRead, or add a
  PreToolUse hook (topic 2.9) that inspects Bash commands.
-->

## Which mechanism?

| Need | Use | Loaded |
| --- | --- | --- |
| Conventions for one folder | `frontend/CLAUDE.md` | When a file in `frontend/` is read |
| Conventions for a file type anywhere | `.claude/rules/tests.md` with `paths: ["**/*.test.ts"]` | When a matching file is read |
| Conventions for everything | `.claude/rules/style.md` without `paths:`, or CLAUDE.md | At start-up |
| Claude must never see a file | `permissions.deny: ["Read(./.env)"]` | Enforced on every call |
