# docs · The team's pages

| File | Exam page | Who imports it | What it holds |
| --- | --- | --- | --- |
| `error-contract.md` | D3.1 | `.claude/CLAUDE.md` | The three things that every error says |
| `commits.md` | D3.1 | `.claude/CLAUDE.md` | What a commit looks like |
| `migrations.md` | D3.1 | `src/database/CLAUDE.md` | How the database changes |
| `onboarding.md` | D3.1 | nobody: it is for people | The first day, with the files that have to load |

```
start claude            .claude/CLAUDE.md      -- @../docs/error-contract.md, @../docs/commits.md
open src/database/...   src/database/CLAUDE.md -- @../../docs/migrations.md
```

A path starts from the folder of the file that names it. That is why one import begins with `../` and the other with `../../`.

**Remember:** an import makes a CLAUDE.md shorter to read, not cheaper: it loads with the file that names it. So the page that only
one folder needs is imported there and nowhere else.
