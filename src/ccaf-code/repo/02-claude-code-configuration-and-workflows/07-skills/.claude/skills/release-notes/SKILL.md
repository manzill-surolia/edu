---
name: release-notes
description: Drafts release notes from the git history since the last tag, grouped into features, fixes and breaking changes. Use when asked for release notes, a changelog entry, or a summary of what changed in a release or since a tag.
allowed-tools: Bash(python:*), Bash(git log:*), Bash(git describe:*), Read
---
<!--
Topic 2.7 · Skills — SKILL.md, frontmatter, triggers, and enterprise deployment
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A skill is a folder with SKILL.md: YAML frontmatter (name, description, optional
    allowed-tools ...) and Markdown instructions, plus optional scripts and reference files.
  - The DESCRIPTION is the trigger. Claude decides to use a skill by matching the user's
    request against it. A vague description = a skill that never runs.
  - Progressive disclosure: only name + description are preloaded; the body loads on
    match; bundled files load only when the body points to them; scripts run without
    their code entering context.
  - Scope and deployment: personal (~/.claude/skills), project (.claude/skills), plugin,
    and organisation-wide (managed / enterprise distribution).
  - Skill vs. slash command vs. subagent vs. CLAUDE.md: when to choose which.

KEY IDEAS
  - Write the description in two parts: what it does, then "Use when ..." with the words
    people actually type ("release notes", "changelog", "what changed since").
  - Put deterministic work in a script (sorting, parsing, git queries): it is cheaper,
    repeatable and testable. Keep judgement (wording, grouping edge cases) for the model.
  - There is no `trigger:` field. Triggering = description match (or the user typing
    /release-notes).
  - Distractor: "Load the release process into CLAUDE.md." It would cost context in every
    session; a skill costs ~one line until it is needed.
  - Distractor: "Skills run in their own context window." No: that is a subagent. A skill's
    instructions are added to the current conversation.

RUN
  Copy the release-notes folder into .claude/skills/ of a git repository, start claude and
  ask "write the release notes since v1.2". The script alone runs offline:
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
