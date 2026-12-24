<!--
Rules that load only for matching paths, and files kept out of reach.

  - .claude/rules/*.md with paths: frontmatter load for matching files.
  - frontend/CLAUDE.md loads when a file in frontend/ is read.
  - Read deny rules in settings.json keep files such as .env away.

Run:
  Reference folder. Inside Claude Code, /permissions shows the effective
  rules and /memory shows which CLAUDE.md and rule files are loaded.
-->

# 04-path-rules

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
  PreToolUse hook (see ../09-hooks/) that inspects Bash commands.
-->

## Which mechanism?

| Need | Use | Loaded |
| --- | --- | --- |
| Conventions for one folder | `frontend/CLAUDE.md` | When a file in `frontend/` is read |
| Conventions for a file type anywhere | `.claude/rules/tests.md` with `paths: ["**/*.test.ts"]` | When a matching file is read |
| Conventions for everything | `.claude/rules/style.md` without `paths:`, or CLAUDE.md | At start-up |
| Claude must never see a file | `permissions.deny: ["Read(./.env)"]` | Enforced on every call |
