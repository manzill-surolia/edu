<!--
Domain 2 · The project's memory for Claude Code: the tools of Larkway Travel Insurance
What it is for: Claude Code reads this file at the start of every session in this folder, so a change follows the
project's own rules. It is guidance for whoever edits the code; it enforces nothing at run time.
Parts: how to run and test, the rules that hold in every program, where a new part goes.
-->
# Larkway's tools for Claude

The tools and look-ups that Claude uses for the claims team of a travel insurer. One program per folder.

- Run a program with `python -m folder.module`, for example `python -m descriptions.document_desk`. Without `--live` it uses
  scripted replies. Run `python -m unittest` before you finish a change.
- **One agent loop:** `run_agent()` in `agent/loop.py`. Import it, don't write another one.
- **A description is a contract in six parts:** PURPOSE, INPUT, RETURNS, USE WHEN, NOT FOR, EXAMPLE. After a change to one,
  run `python -m descriptions.check`: it runs every example and compares the fields that come back.
  The tests do the same for the tools in `errors/` and `builtin/`, and for each agent's list in `roles/`.
- Change the descriptions of tools that are alike together. NOT FOR names the other tool; after a rename, look for the old name.
- **The system prompt holds no word that one of its tools' names begins with** (analyze, extract, verify, retrieve, query;
  find, send, escalate; record, ask, file). If it has to name a tool, it uses the full name. When a tool fits is written in its description.
- Files called `old_*.py` and `PULLING` in `descriptions/prompts.py` are wrong on purpose; never use or repair them.
- A tool returns `{"content": [...], "isError": bool}` and never crashes. An unknown number is an error; a search that finds
  nothing is an answer.
- **A tool that changes something fails with a `Failure`** (`errors/failures.py`), raised where the reason is known:
  transient (the same call can work, the only one with `is_retryable=True`), validation (change the input), business (a rule
  says no: say what is still possible), permission (a specialist decides). `user_message` is for the customer, without codes.
- What a category leads to stands once, in `MOVES` in `errors/recovery.py`. No other code tries a call again. A payment is
  only tried again with the same key.
- **An agent gets the tools of its own job and no others:** `TEAM` in `roles/team.py`. A new tool goes to one agent. When
  another one often needs a small part of it, give that one a narrow tool; for the rest it asks the coordinator.
- **What has to come first is held by code**, in `must_wait()` in `roles/gate.py`. It reads the result of the earlier call, not
  that there was one, and its error names the call to make.
- Don't send `tool_choice` `any` or `tool` yourself: the default model answers them with a 400 error. Use `run_first()` in
  `roles/first_call.py`, or `must_call_a_tool()` there, which sends `any` to a model that takes it. Never change `tools` or
  `system` inside a conversation.
- **MCP servers for everybody stand in `.mcp.json`**, one that you only try out in your own `~/.claude.json`. A secret is a `${NAME}`
  without a default, and `servers/variables.example` explains it.
- `servers/claims_server.py` offers `TOOLS` from `descriptions/contracts.py`; write no second description there. Only what a tool
  finds that Claude Code's Grep can't see is added, in `BEYOND_GREP`. After a change run `python -m servers.try_server`. Give it
  only what no existing server has: issues belong to GitHub's.
- A list to read, such as all policies, is a resource. What must be right at this moment, or changes something, is a tool.
- `builtin/claims-portal/` is the code that the agent of `builtin/portal_desk.py` works on. Issue #7 in `portal/letters.py`, the second names in
  `portal/wording.py`, the failing test and the three equal slips are there on purpose; don't repair them. A run changes a copy in memory.
- The tools in `builtin/toolbox.py` keep the names and fields of Claude Code's own. They refuse with a `Refused`, in words that say what to
  do instead. How to search and change code is written in `builtin/rules.py`; it holds for your own work here too.
- Only tool code talks to `backend/`. A figure from a policy comes with the policy's own sentence (`source_quote`).
- A new kind of question goes into `demo/desk_questions.py` with the tool it needs. Never copy one into a description.
  A new way to fail goes into `FAILURES` in `demo/payout_requests.py`, with its category. After a change to the portal, compare `FLOW` and
  `USERS` in `demo/portal_jobs.py`.
- Judge a run by its calls and results, by `READS` and `REPORTS` in `backend/store.py`, by `PAYOUTS` and `TICKETS` in `backend/payouts.py`,
  and for code by `changes()` and `check()` in `builtin/working_copy.py`, never by what the answer says.
- Imports of `anthropic` and `mcp` stay inside the functions that need them, so that the scripted runs need no packages.
- Never read or print `.env`.
