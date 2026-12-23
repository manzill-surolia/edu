# Exercise 4: Design and Debug a Multi-Agent Research Pipeline

A coordinator sends research to two subagents (web search and document analysis) and has a third combine what they found. The topic is remote work and productivity. All sources, organisations and numbers are invented.

| Folder | What it does | Exam page |
| --- | --- | --- |
| `coordinator/` | The whole pipeline, the agent loop, delegating with the Agent (exam: Task) tool, two subagents at once | E4.1, E4.2 |
| `subagents/` | Web search, document analysis, synthesis: one job each, a fresh context each | E4.1 |
| `findings/` | The shape of a finding, the check of its excerpt and date, and the link to its source | E4.3 |
| `errors/` | The deadline, the error the coordinator receives, and the gaps in the report | E4.4 |
| `synthesis/` | Drafts that are checked, and a report that keeps both sides of a conflict | E4.3, E4.5 |
| `sources/` | The pretend web pages and documents, and the two tools that read them | |
| `demo/` | Sample questions and scripted Claude replies, so everything runs without a key | |
| `tests/` | One test file per exam page and one for the whole pipeline: `python -m unittest` | |

```
question -> coordinator/pipeline.py, only tool: Agent (delegate.py)
                 |                         |
                 v  one response, one brief per call (parallel.py)
     subagents/web_search.py     subagents/document_analysis.py
                 |                         |
                 v                         v
     sources/: search_web        sources/: read_document
                 |                         |
                 v                         v
     findings, or an error       findings, or an error
     (findings/, errors/)        (findings/, errors/)
                 |                         |
                 +-----------+-------------+
                             v  every checked finding, written into the brief
                 subagents/synthesis.py, no tools
                             |
                             v
     synthesis/: check the draft -> report with sources, conflicts and gaps
```

`python -m coordinator.pipeline` runs this whole picture. Each exam page runs one part of it, so you can see that part alone.

**Remember:** a subagent knows only its brief, a finding travels with its source, and a failure is reported, not hidden.

## Run it

```bash
python -m coordinator.pipeline
```

That uses scripted replies: no key, no cost, the same output every time. The question has four parts. Three subagents start in one response, one search hangs, and two studies disagree. The report has a place for each part: well established, contested, one source only, not covered.

The exam pages: `coordinator.delegate`, `coordinator.parallel`, `findings.attribution`, `errors.coverage`, `synthesis.conflicts`. Each ends with `PASS` or `FAIL` lines for what the exercise asks you to test. In a scripted run they show that the code around Claude works. They say nothing about how well Claude does.

The seconds in `coordinator.parallel` are simulated. Add `--live` to measure real time.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m coordinator.pipeline --live`

`coordinator.agent_sdk --live` runs the same team in the Claude Agent SDK. The other files call the Messages API directly. If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3 ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

Real Claude words its briefs and reports differently each time, so a check can print `FAIL`, or the pipeline `NOT READY`, in a live run. That is the check doing its job: read the lines above it to see what happened.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.claude/settings.json` | Blocks Claude's file tools from reading `.env`. Claude Code enforces a permission rule; `CLAUDE.md` can only ask |
