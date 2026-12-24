# workflow · How the team works with Claude Code

| File | What it does |
| --- | --- |
| `plan_or_direct.py` | Picks plan mode, direct execution or the Explore subagent for four tickets |
| `iterate.py` | Interview, examples and tests first; then sends failures back until all pass |
| `long_sessions.py` | Two days on one bug: Explore, notes, `/compact`, resume and fork |
| `notes/refund-bug.md` | The scratchpad file Claude keeps while it works |
| `notes/fingerprints.json` | Sample data: what the files in `src/refunds/` looked like on Monday evening. In a git repository, `git diff --name-only <Monday's last commit>` tells you the same |

| The task | Start with |
| --- | --- |
| One clear change | Direct execution |
| Open decisions, or many files | Plan mode |
| A question about a lot of code | The Explore subagent |
| A result you can't describe in one sentence | An interview, then examples and tests |
| More than one day of work | Notes in a file, a named session, `--resume` |

**Remember:** decide before the first edit. A plan, an example or a note costs a minute; redoing edits costs an hour.
