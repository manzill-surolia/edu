# hooks · Task 1.5: hooks before and after a tool

| File | Exam page | What it does |
| --- | --- | --- |
| `payout_desk.py` | D1.5 | The program. `desk_hooks()` is the list of the five hooks, `handle()` takes one claim to a payout or a person |
| `run_hooks.py` | D1.5 | `Hook`, one line of that list, and `HookedTools`, which runs the hooks around `call_tool` in our own loop |
| `desk_format.py` | D1.5 | PostToolUse: `DeskFormat` turns the date and the status of one system into the desk's format |
| `payout_rules.py` | D1.5 | PreToolUse: `PayoutCap` denies a payout over $2,500. PostToolUse: `ReasonCheck` puts a poor reason on a list |
| `old_hooks.py` | D1.5 | The desk as it was: four versions with one mistake each |
| `sdk_desk.py` | D1.5 | The same five hooks in the Claude Agent SDK |

The payout desk pays customers back who have paid the repair shop themselves. Before it pays, Claude compares three dates from three systems: the policy has to start before the damage, and the last payout on it has to be older than the damage.

```
Claude asks for a tool
   |
   v
PreToolUse hooks of this tool ---- deny --> the tool does not run; the reason is the call's result
   | no opinion
   v
the tool runs: a system answers, or money goes out
   |
   v
PostToolUse hooks of this tool --- a new result, or a line on a list
   |
   v
Claude reads the result
```

| Hook | Its tool | Its one job |
| --- | --- | --- |
| PreToolUse | `pay_out` | Denies the call when the claim comes to more than $2,500, also for a part of it |
| PostToolUse | `get_policy` | `1685577600` becomes `2023-06-01`, status `1` becomes `active` |
| PostToolUse | `get_claim` | `2026-12-03T21:15:00Z` becomes `2026-12-03`, `OPEN` becomes `open` |
| PostToolUse | `get_last_payout` | `12/04/2026` becomes `2026-12-04`, `PD` becomes `paid` |
| PostToolUse | `pay_out` | A reason of fewer than 4 words goes on the review list; the payout stays |

| The old desk's mistake | What it does | What the desk does now |
| --- | --- | --- |
| "ALWAYS convert every date" stands only in the prompt | `12/04/2026` is read as 12 April, and CL-310 is paid although the register has a payout after the damage | A hook that knows the register writes the month first |
| One hook for the results of all tools | It goes by what a value looks like, so the reference `1204004417` becomes a date | One hook per tool, which changes two fields of its own system |
| "NEVER pay more than $2,500" stands only in the prompt | $4,200 goes out | `PayoutCap` before the tool |
| The cap is checked after the tool has run | $4,200 goes out, and a note says that it was too much | The same check, one event earlier |

## Which rule goes where

| The rule | Where it stands | Why |
| --- | --- | --- |
| No payout over $2,500 without a person | PreToolUse hook | A number, no exceptions, and it can't be undone |
| Every date in one format | PostToolUse hook | The comparison is wrong when one format is misread |
| A reason that a customer understands | The prompt, and a PostToolUse hook for the review list | No sharp line. Blocking would delay a payout that is right |
| Is a payout after the damage for the same damage? | The prompt: a person looks | It needs judgement, and now it starts from the right dates |

When a comparison of dates must never go wrong either, put it into the PreToolUse hook as well, in code.

## The same in the Claude Agent SDK

| Here | In the SDK |
| --- | --- |
| `Hook(event, matcher, job, run)` | `hooks={"PreToolUse": [HookMatcher(matcher="mcp__desk__pay_out", hooks=[callback])]}` |
| `hook.run(event)` | `async def callback(event, tool_use_id, context)` |
| `deny()`: `permissionDecision` and its reason | The same dict |
| `new_result()`: `updatedToolOutput` | The same dict. `updatedMCPToolOutput` is the older name, for MCP tools only |
| `on_failure="block"` | The same. Left out, a hook that crashes counts as no opinion, and the call goes on |
| Hooks run one after the other, each with the tool's own result | They run side by side. When two of them rewrite one result, only one rewrite reaches Claude |

- A matcher made only of letters, digits, `_`, `-`, spaces, `,` and `|` is compared with the whole name, so `mcp__desk__get` matches nothing. Any other character makes it a regular expression: `mcp__desk__get_.*` matches the three tools that read.
- A failed call fires `PostToolUseFailure`, not `PostToolUse`.
- A PreToolUse hook can also change the input (`updatedInput`), and a hook can add a line for Claude (`additionalContext`).
- In Claude Code the same events run shell commands from `.claude/settings.json`.

## When something goes wrong

| What happens | What the desk does |
| --- | --- |
| A date or a code that the hook can't convert, or a field with a new name | The value becomes `null`, `cannot_read` names it, and the prompt says that such a claim goes to a person |
| The amount is missing or is a text | `PayoutCap` crashes, and `on_failure="block"` turns that into a refusal |
| Claude tries a part of a claim over the cap, or several payouts that add up to more | The whole claim and its earlier payouts count, so the hook denies the call |
| The reason is missing or blank | The tool returns an error: a payout needs one. Only a poor one is paid and listed |

`workflow/gate.py` is the same idea without the SDK's shapes: it asks which steps are done, a hook asks about one call.

The old versions run with scripted replies only. The scripted Claude reads the date wrongly and asks for $4,200 on purpose, so that the hooks have something to do; how often a real model does that is not measured here. A `--live` run works on the four claims with real Claude, about 17 calls.

**Remember:** a PostToolUse hook repairs a result before Claude reads it. A PreToolUse hook stops a call before anything has happened.
