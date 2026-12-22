# Domain 1 · Agentic Architecture & Orchestration (27%)

The largest domain on the exam. It asks one question over and over: **who controls the next step,
the code or the model, and what keeps that safe?**

| Folder | Topics | What it covers |
| --- | --- | --- |
| `01-foundations/` | 1.1 – 1.3 | The action loop, agents vs. workflows vs. chat, when an agent is worth it |
| `02-planning/` | 1.4 – 1.6 | Decomposition, sequential vs. parallel, replanning and ambiguity |
| `03-multi-agent/` | 1.7 – 1.9 | Orchestrator and subagents, topologies, handoff schemas |
| `04-state/` | 1.10 | In-context vs. external memory, resuming a session |
| `05-reliability/` | 1.11 – 1.14 | Error classes, retry and fallback, guardrails in code, human escalation |

## How to read a file

Every file opens with **WHAT THE EXAM TESTS** and **KEY IDEAS** (including the usual wrong answers),
then the code, with a comment block before each step explaining what it does and why.

## Running

All files run offline with no API key: a scripted model or simulated calls stand in for Claude.

```bash
python 01-foundations/action_loop.py
```

Files that also talk to Claude take `--live`
(`action_loop.py`, `task_decomposition.py`, `orchestrator_subagents.py`). They need
`pip install anthropic` and credentials (`ant auth login`, or set `ANTHROPIC_API_KEY`).
Set `CLAUDE_MODEL` to change the model (default `claude-opus-5-6`).

## Five rules to remember

1. Stop on `stop_reason`, never on text; cap iterations in code.
2. Start with the simplest tier: single call, then workflow, then agent.
3. Subagents get a self-contained brief, a fresh context, and only the tools they need.
4. Classify the error before you choose the recovery.
5. Anything with money, security or safety impact is enforced in code, with a human gate for high impact.
