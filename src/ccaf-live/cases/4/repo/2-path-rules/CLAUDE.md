<!--
C4.2 · The project's memory for Claude Code, without the test conventions
What it is for: Claude Code reads this file at the start of every session in this folder, so it holds only what is
true for every file. It used to hold the test conventions of all three areas too: before/CLAUDE.md shows that version.
Parts: the app, then where the test conventions went and what to do when a folder is new.
Claude Code strips a comment like this one from CLAUDE.md files before Claude sees them.
-->
# Gym app

The web app of a gym, grown over years. React with TypeScript in `src/components`, `src/pages` and `src/hooks`;
Express in `src/api`, `src/routes` and `src/middleware`; Sequelize in `src/models` and `src/db`.

- A test sits beside the file it tests: `Button.tsx` and `Button.test.tsx`.
- Frontend code uses `import`, the rest uses `require`.
- Never read or print `.env`.

## Where the test conventions are

- One rule per area in `.claude/rules/`. A rule loads by itself when you read, write or edit a test file of its area.
- Don't add test conventions to this file: it loads in every session, whatever the work is about.
- Tests in a new folder: add the folder to the `paths` of one rule, then run `python -m unittest`. It fails when a
  test file has no rule, or two.
