# Scenario 3: Multi-Agent Research System

A coordinator sends research tasks to subagents (web search, document analysis, synthesis, report writing) and
produces a report in which every claim has a source. The question it works on: how do cities cut heat in summer?

**The sources are invented.** The cities, institutes and numbers exist only in `team.py`; don't quote them.

| Page | What it shows |
| --- | --- |
| `01_coordinator.py` | S3.1 A coordinator with subagents that see only their own prompt |
| `02_plan_and_spawn.py` | S3.2 Checking that the subtopics cover the question, then running them in parallel |
| `03_scoped_tools.py` | S3.3 Tools per subagent, and a narrow `verify_fact` for synthesis |
| `04_claims_and_conflicts.py` | S3.4 Findings with source, date and excerpt; conflicts kept, not averaged |
| `05_timeout_vs_empty.py` | S3.5 A timeout is not an empty result; partial results and coverage notes |
| `06_full_pipeline.py` | S3.6 The full pipeline: follow-up rounds, a cited report, restart after a crash |

Helper files:

- `team.py`: the invented sources, the tools, the subagent definitions and the loop that runs one subagent.
- `agent_sdk_team.py`: an extra. The same team on the Claude Agent SDK, which has the `Agent` tool and the subagent
  loops built in. It is the shorter way to do this in a real project.

The pages run the subagents with the plain Messages API so that every step is visible.

## Run it

```bash
python 01_coordinator.py
```

That uses scripted replies: no key, no cost, the same output every time.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python 01_coordinator.py --live`

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3
([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

Each live run starts several subagents, so it uses more tokens than a single question. With `--live`,
`06_full_pipeline.py` keeps its files in `research-run/`; delete that folder to start over.
