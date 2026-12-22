# 05-team-claude-md · Topic 2.5

- `CLAUDE.md` is the topic file: a team CLAUDE.md written to be followed. Its header
  comment lists what makes an instruction effective.
- `before-CLAUDE.md` is the same file as teams often first write it: long, vague, full of
  things Claude already knows. Compare the two side by side.

Checklist used for the rewrite:

1. Every line is specific and checkable ("run `npm run check`", not "write clean code").
2. Commands are spelled out exactly, with the flags the team uses.
3. Only what Claude cannot infer from the code: project quirks, decisions, gotchas.
4. Short. Every line costs context in every session. Split long guides out with `@imports`
   or path-scoped rules.
5. Emphasis (IMPORTANT, MUST) only on the one or two rules that really matter.
6. Hard requirements are also enforced in settings or hooks; CLAUDE.md is guidance.
