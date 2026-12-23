<!--
Domain 1 · The project's memory for Claude Code: the claims desk of Brightwater Insurance
What it is for: Claude Code reads this file at the start of every session in this folder, so a change follows the
project's own rules. It is guidance for whoever edits the code; it enforces nothing at run time.
Parts: how to run and test, the rules that hold in every program, where a new part goes.
-->
# Claims desk

An agent that decides where an insurance claim goes: to payment, or to a person. One program per folder.

- Run a program with `python -m folder.module`, for example `python -m loop.agent_loop`. Without `--live` it uses
  scripted replies. Run `python -m unittest` before you finish a change.
- **One agent loop:** `run_agent()` in `loop/agent_loop.py`. Import it, don't write another one. The loops in
  `loop/old_loops.py` are wrong on purpose; never use or repair them.
- Only `stop_reason` ends a run. `MAX_ROUNDS` is a safety net: don't lower it to save calls.
- Only `tools/` talks to `backend/` on the agent's behalf. A tool returns `{"content": [...], "isError": bool}`.
- When a tool fits is written in its description, not in the system prompt.
- **A subagent knows only its brief.** `write_brief()` in `coordinator/brief.py` builds it from one claim's `Case`. Never
  pass a history or another claim on. `coordinator/old_desk.py` is wrong on purpose; never use or repair it.
- **Findings that a person will check travel as fields:** `claim`, `evidence`, `source`, `date` and `confidence`
  (`subagents/findings.py`). Keep them apart all the way to the note.
- A subagent uses the tools in its definition and no others; only a coordinator has `Agent`. `subagents/old_team.py` is
  wrong on purpose; never use or repair it.
- **Every call of the email desk goes through its gate** (`workflow/gate.py`). A new step gets a rule in `why_closed()`, not
  a line in the prompt. The gate opens on a tool's result, never on what Claude says. `workflow/old_desk.py` is wrong on
  purpose; never use or repair it.
- **The payout desk's hooks** are listed in `desk_hooks()` in `hooks/payout_desk.py`: one hook per tool and job. A new system
  gets its own `DeskFormat`; no two hooks may rewrite the result of one tool. A limit that must hold is a PreToolUse hook with
  `on_failure="block"`, never a check after the tool. `hooks/old_hooks.py` is wrong on purpose; never use or repair it.
- **The audit desk** (`decomposition/`) picks the shape of a job in `shape_of()`, before any call. A claim file is a chain: one
  document per call, then one call across that gets the linked facts and never the points found so far. A call without a usable
  answer means "not read": the document waits.
- An open question gets a plan that changes. Only a look-up on the plan runs, and a cause is filed only when the look-ups
  explain 80%. Don't write the steps into the prompt. `decomposition/old_desk.py` is wrong on purpose; never use or repair it.
- **A saved session is never resumed blindly** (`sessions/`). A question goes through `ask()` or `compare()`, which look at the
  replaced documents first; `run()` alone doesn't. Every session gets the same `SYSTEM` and tools: a new rule goes into the next
  message. `sessions/old_desk.py` is wrong on purpose; never use or repair it.
- A subagent that fails returns an error with its kind, the query and what was found, never an empty result.
- Judge a run by `PAYMENTS`, `HANDOVERS`, `REPORTS`, `NOTES`, `REVIEWS`, `AUDITS` and `PROPOSALS` in `backend/store.py`, never by what
  the answer says.
- Imports of `anthropic` and `claude_agent_sdk` stay inside the `--live` path, so that the scripted runs need no packages.
- Never read or print `.env`.
