<!--
C3.5 · The project's memory for Claude Code: start together, close the gaps, then publish
What it is for: Claude Code reads this file at the start of every session in this folder, so a change to the project keeps
the two rules. It is guidance for the person or model who edits the files; it enforces nothing.
What enforces the rules at run time: coordinator/spawning.py and coordinator/coverage.py. Parts: how to run, the two rules,
where each thing goes.
-->
# Research team: side by side, and no open gap

A coordinator starts search subagents, has synthesis write the report, closes its gaps and then publishes it.

- Run it with `python -m coordinator.research` (scripted replies) and test it with `python -m unittest` before you finish a change.
- **Rule 1, start together:** subagents that don't need each other's results start in one reply of the coordinator. The check
  is `held_back()` in `coordinator/spawning.py`. A new kind of subagent that does need results waits there, as synthesis does.
- **Rule 2, close the gaps:** nothing is published while a gap has had no search of its own, or while the report is older than
  a finding. The check is `not_yet()` in `coordinator/coverage.py`. Don't move either rule into a prompt.
- A gap is found in two ways: synthesis names it, and code counts the sources. Keep both.
- Each area and region gets at most two searches. Without that limit, a gap that nobody can close would never let a report out.
- `run_calls()` in `coordinator/research.py` sends all results of one reply back in one message. Keep it that way.
- Synthesis has no tools. Don't give it a search tool: new research goes through the coordinator.
- The scripted run has no threads and no real clock. Its seconds are in `backend/library.py`. Never call them measured.
- Every source in `backend/library.py` is invented. Never read or print `.env`.

If you are the research coordinator or one of its subagents, skip this file and do the task you were given.
