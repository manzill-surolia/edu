# subagents · Task 1.3: define, start and brief subagents

| File | Exam page | What it does |
| --- | --- | --- |
| `approval_note.py` | D1.3 | The program. `NoteDesk` is the coordinator of one note: it starts three researchers at once, then a writer |
| `definitions.py` | D1.3 | The four definitions: description, prompt and tools of each subagent |
| `findings.py` | D1.3 | The fields a finding travels in, and three checks: what comes back, what the writer is given, what the note says |
| `old_team.py` | D1.3 | The note as it was tried first: three versions with one mistake each |
| `sdk_team.py` | D1.3 | The same team in the Claude Agent SDK, with its `AgentDefinition` and its `Agent` tool |

CL-303 is paid from the storm fund, which is on hold, so Dana Cole has to approve it. She wants a note she can check:
every point with its source and its date.

```
coordinator: one reply with three Agent calls
   |-- incident-search --> 2 findings --|
   |-- policy-analysis --> 2 findings --|--> all results in one message
   |-- shop-check -------> 2 findings --|
   v
coordinator: Agent call for note-writer, with all 6 findings in its prompt
   |
   |-- code: is every finding in there? --> no: the call goes back with what is missing
   v
note-writer --> file_note --> code: which points lead back to a finding?
```

| First version | What became of the note | What the code does now |
| --- | --- | --- |
| `Agent` is not on the coordinator's list | Nobody starts, and a person gets the claim | `ALLOWED_TOOLS` has it; no subagent does |
| The coordinator isn't told that a subagent sees only its prompt | 1 point that fits any claim, 0 with a source, after 4 replies | The prompt and the tool say so, and code checks the writer's prompt |
| The findings are retold in sentences | 6 points, 0 with a source. The shop "was warned", but not when | Each finding keeps its source and date in fields of their own |

One finding, as it travels:

```json
{"claim": "Hale Roofing was warned for sending one invoice twice.", "evidence": "Hale Roofing was warned for sending one invoice twice.",
 "source": "trade register", "date": "2021-05-10", "confidence": "high"}
```

The date changes what Dana reads: the warning is from 2021, and in 2026 the shop passed its check.

The writer has done its job when the note is filed, even when its last message is empty. A researcher's empty message is an
error: there is nothing in it to pass on.

| On the exam | In the Agent SDK today | In this folder |
| --- | --- | --- |
| The tool is called `Task` | It is called `Agent` since Claude Code 2.1.63; `Task` still works as an alias | `Agent` in `tools/note_tools.py` |
| `allowedTools` must have `Task`, or no subagent starts | `allowed_tools` only approves calls in advance, and `Agent` needs no approval. `disallowed_tools`, or a `tools` list without it, takes it away | `ALLOWED_TOOLS` is a real limit: a call outside it is refused |
| Subagents never see the coordinator's history | True, but for a subagent of type `fork`, which copies it. `sdk_team.py` turns that off with `Agent(fork)` | `run_subagent()` starts a new history for each one |
| Several `Task` calls in one reply run at the same time | True. Subagents also run in the background by default, so later calls can overlap with them | `side_by_side()`: threads with `--live`, one by one in the scripted run |

The same definition as a file for Claude Code, `.claude/agents/shop-check.md` (shown here only; this project keeps its
definitions in Python):

```markdown
---
name: shop-check
description: Reads what the trade register has on the shop that sent the invoice. For every claim with a repair invoice.
tools: mcp__desk__read_shop
---
You check repair shops for an insurer. Report every entry the register has on the shop, old ones too, each with its date.
```

The first versions run with scripted replies only. Their scripted coordinator does what its prompt says and no more; how
often a real model forgets to pass something on is not measured here. A `--live` run writes one note with real Claude,
about a dozen calls.

**Remember:** a subagent knows its definition and its prompt. If a finding, a source or a date isn't in there, it doesn't exist for it.
