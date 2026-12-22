# ccaf-examples

<!--
  One worked example for every topic of the Claude Certified Architect — Foundations (CCAF) exam syllabus.
  The folders follow the five exam domains in blueprint order; inside each, the files follow the syllabus order.

  HOW TO READ IT
    - Every topic file starts with a header block: the syllabus topic, its domain and weight,
      WHAT THE EXAM TESTS, KEY IDEAS (with the usual wrong answers), and how to RUN it.
    - The code below the header is explained by multi-line comments before each step: what it does and why.
    - Every folder has a README.md that says what is in it and which topic each file covers.
    - Online, the same files are at https://edu.manzill.com/ccaf-code: tree on the left, code in the middle,
      the syllabus on the right.
-->

## Domains

| Folder | Domain | Weight | Topics |
| --- | --- | --- | --- |
| `01-agentic-architecture-and-orchestration/` | Agentic Architecture & Orchestration | 27% | 1.1 – 1.14 |
| `02-claude-code-configuration-and-workflows/` | Claude Code Configuration & Workflows | 20% | 2.1 – 2.12 |
| `03-prompt-engineering-and-structured-output/` | Prompt Engineering & Structured Output | 20% | 3.1 – 3.11 |
| `04-tool-design-and-mcp-integration/` | Tool Design & MCP Integration | 18% | 4.1 – 4.10 |
| `05-context-management-and-reliability/` | Context Management & Reliability | 15% | 5.1 – 5.8 |

## Setup

```bash
python -m venv .venv
pip install -r requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

- Python 3.10 or newer.
- Files that call the API read the model from `CLAUDE_MODEL` (default `claude-opus-5-6`).
- Many files also run offline: they replay scripted model replies, so you can step through the logic with no key.
  Each folder's README lists which ones.
- No file contains an API key. Keep it that way: use `ant auth login` or an environment variable.

## Heads-up from the syllabus

The course description mentions `.claudeignore`, but there is no `.claudeignore` in Claude Code.
Files are kept out of Claude's reach with `Read` deny rules in `settings.json` (see topic 2.4).
