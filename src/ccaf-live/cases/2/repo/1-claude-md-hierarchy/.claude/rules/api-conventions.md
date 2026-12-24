---
# Path rule: the API standards, for the files in src/api/ only.
#   - Loaded by: Claude Code, when Claude reads or edits a file that
#     matches paths, for example src/api/users.js.
#   - A test in src/api/ matches this rule and testing.md: it gets both.
#   - Claude Code removes this frontmatter, comments too, before Claude.
paths: ["src/api/**/*"]
---

# API handlers

- Use async and await, with a try/catch in every handler.
- Answer with `{ success, data, error }`. Add a `code` when something failed.
- Check the input in middleware, before the handler runs. Bad input gets a 400.
- Log every error with its endpoint and method.
