# demo · The request, and a scripted Claude

| File or folder | Used by |
| --- | --- |
| `requests.json` | `choose/mode.py`: 7 requests with a text to look for (`finds`), the open questions, and the way the team chose. `null` means: count what is tied to Express |
| `migration_session.py` | `session/migrate.py`, `session/claude_code.py` and the tests |
| `plan-1.json`, `plan-2.json` | The two plans that the scripted Claude presents |
| `direct/` | What it writes without a plan: `users.js`, `app.js`, `package.json` |
| `phase-1/` | What it writes after the approval: 8 files, the two shared parts first |

The files in `direct/` and `phase-1/` have the names of the files they replace in `src/`. They are JavaScript that runs:
`python -m session.save_copy phase-1` makes a complete shop with them.

| An error in `GET /users/:id` | Answer |
| --- | --- |
| Before | 404 `{ success: false, error: { code: "NOT_FOUND", message: "No such user" } }` |
| `direct/` | 500 `{ success: false, error: "Cannot destructure ..." }`: another code, another shape, and a message from inside |
| `phase-1/` | 404, the same as before |

With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude plans.
