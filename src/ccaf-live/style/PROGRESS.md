# Code comments and simple lines: what is done, what is next

Two passes over the Python code of every project, each merged as its own pull request. Tick a project here when it is merged.

1. **Comments**, in the style of `GOOD_COMMENTS.md`: comments and type names only, no code change.
2. **Simple lines** ("One line does one thing", `../AUTHORING.md`): split the lines that `check_unnest.py` calls NESTED.

| Project | Comments | Simple lines (nested lines on 2026-12-25) |
|---|---|---|
| Domain 1 | done | to do (93) |
| Domain 2 | done | to do (26) |
| Domain 3 | done | to do (52) |
| Domain 4 | in progress | to do |
| Domain 5 | in progress | to do |
| Scenarios 1–6 | to do | to do (25, 20, 32, 34, 15, 27) |
| Exercises 1–4 | to do | to do (17, 33, 28, 44) |
| Case studies 1–6 (24 projects, `cases/N/repo/<k>-<name>`) | to do | to do (345 in all) |

## How to do a project

- Only functions that hold a step, or that a bullet lights. Data (a `TOOLS` list, a prompt), tests and printed text stay as they are.
- One agent per task folder, each with its own files; then a second reader checks every added line against the code under it.
- For a project not commented yet, do both passes at once: it saves a round.
- `python style/align.py <file>` lines up the columns of the rows.
- `python check_unnest.py <project>` must end with OK: same functions, same output on two runs, tests pass.
- `python build_live.py --only <project>`, then `python build.py --strict` from the repo root on a clean checkout.
- In a browser: each bullet lights lines of its own file, no page errors, light and dark, phone width.
