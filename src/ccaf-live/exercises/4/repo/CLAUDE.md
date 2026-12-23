# Research team

A coordinator that sends research to subagents and reports what they found, with sources, conflicts and gaps.

- Run the whole pipeline with `python -m coordinator.pipeline`, or one part with `python -m folder.module`, for example `python -m coordinator.delegate`. Without `--live` they use scripted replies.
- Run the tests with `python -m unittest` before you finish a change.
- A subagent sees only its brief. Whatever it needs, findings included, goes into that brief.
- A new subagent is a file in `subagents/` and a line in `AGENTS` in `subagents/team.py`. If it brings findings, add its name to `RESEARCHERS` there too, or the checks leave it out. Give it only the tools its job needs.
- Rules for the report are checked in code (`findings/`, `synthesis/conflicts.py`, `errors/coverage.py`), not only asked for in a prompt.
- A failed subagent returns `errors/context.py`'s structure, never an empty list.
- Never read or print `.env`.
