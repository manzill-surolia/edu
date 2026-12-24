<!--
The lead's own CLAUDE.md before the fix: 14 team standards on one laptop.
  - It stands in for ~/.claude/CLAUDE.md on the team lead's machine.
  - Claude Code reads that file in every project the lead opens,
    and for nobody else. Git never sees it.
  - Here only the audit reads it.
  - Parts: the team's standards under four headings (the mistake),
    and the lead's own taste under the last one.
-->
# My Claude Code settings

## React components
- Write function components with hooks. No class components.
- Describe the props with a TypeScript interface or PropTypes.
- Use named exports. No default exports.
- Explain complex logic in a JSDoc comment.

## API handlers
- Use async and await, with a try/catch in every handler.
- Answer with `{ success, data, error }`. Add a `code` when something failed.
- Check the input in middleware, before the handler runs. Bad input gets a 400.
- Log every error with its endpoint and method.

## Tests
- Cover the success path, the error path and the edge cases.
- Name a test after the behaviour, such as "shows the user's name".
- Test what a user or caller sees, not how the code does it.
- Keep at least 80% of the lines of every file covered.

## Reports
- Read from the reporting copy of the database, never from the live one.
- Count money in whole cents. Format it in the last step only.

## Only for me
- Keep answers short.
- Show me the diff before you explain it.
