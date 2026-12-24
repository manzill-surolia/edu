# roles · Task 2.3: each agent has the tools of its own job

| File | What it does |
| --- | --- |
| `event_desk.py` | The program: the same findings for the old writer, then the whole team. `EventDesk` is the coordinator |
| `team.py` | `TEAM`: the three agents, each with its prompt and its short list of tools |
| `team_tools.py` | Four new tools: `record_event`, `verify_fact`, `ask_coordinator`, `file_report` |
| `first_call.py` | What each `tool_choice` allows, how to get the first call without forcing it, and `must_call_a_tool()`, which sends `any` |
| `gate.py` | Which call has to wait, and for what |
| `old_team.py` | The writer as it was: ten tools, and no check before a report is filed |

The claims team wants a short report on one event: flight TA214 and the strike in Porto. What happened, and what do we pay?

```
claim form DOC-34
   |
   v
researcher ------> findings --+
   record_event first         |
claims checker --> findings --+--> writer --> file_report --> the claims team's folder
                                    |   ^          |
                    verify_fact <---+   |          gate: is every figure checked?
                    (small, often)      |
                                    ask_coordinator --> researcher
                                    (new research, seldom)
```

| Agent | Its tools | What it can't do |
| --- | --- | --- |
| researcher | `record_event`, `retrieve_external_url`, `retrieve_internal_document`, `query_document_index` | Say what is paid, file a report |
| claims checker | `verify_claim_against_policy`, `extract_coverage_terms` | Open web pages |
| writer | `verify_fact`, `ask_coordinator`, `file_report` | Search, open a page or a policy |
| the old writer | all six of the document desk, all three of the payout desk, `file_report` | Nothing |

The old writer opened the policies to be sure of the amounts, and reported the limits. The claims checker had the right amounts.

`fitted()` in `team.py` cuts the NOT FOR texts to the list. They were written for the full set, and `retrieve_internal_document` sent
to `analyze_document`, which the researcher doesn't have.

## tool_choice

| `tool_choice` | What Claude may do | Use it when |
| --- | --- | --- |
| `{"type": "auto"}` | Call a tool, or answer in text | Text is a fine answer too |
| `{"type": "any"}` | Call one of the tools, it picks which | You need a call, and more than one tool may be right |
| `{"type": "tool", "name": "record_event"}` | Call this tool | You know which one has to come first |

- Force the first request only. With a forced call in every request Claude could never end its turn. `first_choice` in
  `agent/loop.py` goes out once, and the later requests use auto.
- Claude Opus 5.6, Opus 5.5, Sonnet 5.6, Sonnet 5.5 and the Fable and Mythos 5.1 and 5.2 models answer the last two with a 400 error
  ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)). So this project sends auto, names the tool in the request
  and checks that it was called. With another model you can hand `run_first()` the forced choice as `first_choice`.
- `must_call_a_tool()` really sends `{"type": "any"}`: the reply is a `tool_use` block, with no text before it, and Claude picks the
  tool. It sends `thinking: {"type": "disabled"}`, which only some models take ([docs](https://platform.claude.com/docs/en/build-with-claude/thinking/turn-off)):
  when `CLAUDE_MODEL` refuses `any` or that setting (Opus 5.6, the Fable and Mythos models, ...), it goes to Claude Haiku 5.5.
  `any` also fails with a thinking budget (`"type": "enabled"`); with adaptive thinking Claude simply skips the thinking. Step 7 of the
  run shows the first reply with auto, then the reply with `any`: one `tool_use` block, no text (in the scripted run a call of
  `record_event`; with `--live` Claude picks the tool).
- `strict: true` on `record_event` holds the input to its schema. It doesn't make Claude call the tool, and it doesn't make the values right:
  code compares them with the form.
- The library page takes a tool off the list once it was used. Don't do that inside a conversation: Opus 5.6 can answer with a 400 error
  when `tools` changes ([docs](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks)). The list stays, and the gate says no.

## The gate

| Call | Waits until | Otherwise |
| --- | --- | --- |
| Any look-up | `record_event` has taken down the event, and its facts stand in the form | An error that names `record_event` |
| `file_report` | `verify_fact` has found every figure in the source of its line | An error that lists the figures |

The library page shows the same with a refund: `process_refund` waits until the return policy was checked. A forced check only makes sure
that the check runs. The gate reads what it found.

It can't see everything: a number in words ("seven hours"), a sentence without a figure, a right figure in a wrong place, or a claim that
the report leaves out. But a line with a checked figure always names its source, so a person can look it up.

## In the Agent SDK

| Here | There |
| --- | --- |
| `Role.tools` | `AgentDefinition(tools=[...])`. Without `tools` a subagent gets every tool that subagents can have |
| A call that isn't on the list is refused | The same `tools` list. `allowed_tools` is something else: it approves calls in advance, and takes no tool away |
| `must_wait()` | A `PreToolUse` hook that returns `permissionDecision: "deny"` with a reason |
| `EventDesk` | A main agent that starts subagents with the `Agent` tool (alias `Task`). Here the order is always the same, so code does it |

The library page reports 18% wrong picks before and 2% after. This project can't confirm that: its picks are scripted. With
`--live`, real Claude does both parts, about 20 calls. Its old writer may leave the web alone; the list still lets it go there.

**Remember:** a tool that isn't on the list can't be chosen, and a gate in code can't be skipped.
