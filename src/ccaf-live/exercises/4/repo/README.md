# Exercise 4: Design and Debug a Multi-Agent Research Pipeline

A coordinator sends research to two subagents (web search and document analysis) and has a third combine what they
found. The topic is remote work and productivity. All sources, organisations and numbers are invented.

| Page | What it shows |
| --- | --- |
| `step1_coordinator.py` | E4.1 A coordinator that delegates, and briefs that stand alone |
| `step2_parallel.py` | E4.2 Two subagents at once, and the time it saves |
| `step3_findings.py` | E4.3 Findings that keep their source |
| `step4_errors.py` | E4.4 A subagent times out, and the report says what is missing |
| `step5_conflicts.py` | E4.5 Two credible sources disagree, and the report keeps both |

Each step imports the ones before it.

- `sources.py` holds the invented web pages and documents, and the two tools that read them.
- `step1_agent_sdk.py` is the team from step 1 in the Claude Agent SDK (`--live` only).
- `claude_env.py` switches between scripted replies and real Claude.

## Run it

```bash
python step1_coordinator.py
```

That uses scripted replies: no key, no cost, the same output every time. The seconds in step 2 are simulated; run it with
`--live` to measure real time.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python step1_coordinator.py --live`

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3
([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

Real Claude words its briefs and reports differently each time, so a check can print `FAIL` in a live run. That is the check
doing its job: read the lines above it to see what happened.
