# memory · Task 3.1: where a standard has to be written

| File | Exam page | What it does |
| --- | --- | --- |
| `who_gets_what.py` | D3.1 | The program. It starts sessions for the developers, opens files, and compares what loaded with what the team agreed on |
| `old_setup.py` | D3.1 | The set-up before, with its mistakes, and a repair that doesn't work |

The files it reads are the real ones of this project:

| Who needs the standard, and for what? | It is in | It loads | In git |
| --- | --- | --- | --- |
| Everybody, for every file | `.claude/CLAUDE.md`, and the pages in `docs/` that it imports | At the start | Yes |
| Everybody, for one kind of file | `.claude/rules/react-testing.md` and the four other rules, with `paths` | When a file matches | Yes |
| Everybody, for one folder | `src/database/CLAUDE.md`, and the page that it imports | When Claude works in that folder | Yes |
| Only me | `~/.claude/CLAUDE.md` (here `home-example/`) | At the start, in all my projects | No |

| The mistake before | What a new developer's Claude gets | Now |
| --- | --- | --- |
| The React standards are in Nadia's home folder | None of the three | A rule that follows `*.test.tsx` into every folder |
| The API standards are in three folders | Two of four in `handlers/`, none in the new `webhooks/` | One rule for `src/api/` |
| "No query in a handler" is in the database's folder | Nothing when it opens a handler | A rule with two patterns, database and API |
| What holds for every file was only said aloud | Nothing | `.claude/CLAUDE.md` |

**How to look at a real session.** The exam's answer is `/memory`. Today `/context all` is the better check for the start: it lists
the memory files that loaded, and `/memory` also lists places where you have no file yet. What loads later is not in that list: for
a folder's CLAUDE.md a `Loaded` line appears in the terminal. A hook on the event
[`InstructionsLoaded`](https://code.claude.com/docs/en/hooks#instructionsloaded) gets every file, rules too, with the reason.

**Two limits.** Text in context is a request that Claude usually follows. What must never happen needs a `deny` rule or a hook. And
when two files disagree, none wins: Claude may follow either, so write each standard once.

**Remember:** ask who needs a standard, and for which files. If the answer is "the team", it goes in git.
