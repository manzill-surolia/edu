---
name: release-notes
description: Drafts release notes from the git history since the last tag, grouped into features, fixes and breaking changes. Use when asked for release notes, a changelog entry, or a summary of what changed in a release or since a tag.
allowed-tools: Bash(python:*), Bash(git log:*), Bash(git describe:*), Read
---
<!--
The release-notes skill: drafts release notes from the git history.

  - Claude loads it when a request matches the description above.
  - A script collects the commits; reference.md holds the house format.

Run:
  Copy the release-notes folder into .claude/skills/ of a git repository,
  start claude and ask "write the release notes since v1.2".
  The script alone runs offline:
    python scripts/collect_commits.py --demo
-->

# Release notes

Follow these steps in order.

1. Collect the commits. Run:
   `python .claude/skills/release-notes/scripts/collect_commits.py $ARGUMENTS`
   With no argument it uses the latest tag. It prints JSON grouped by type
   (`feat`, `fix`, `breaking`, `other`). Do not re-run `git log` yourself.
2. Read `reference.md` in this folder for the house format and an example.
3. Draft the notes:
   - Rewrite commit subjects for users: say what changed for them, not what the code does.
   - Merge commits that describe the same change.
   - Put breaking changes first, each with a one-line migration step.
   - Skip `other` commits unless they change behaviour users can see.
4. Show the draft and ask before writing it to `CHANGELOG.md`.
