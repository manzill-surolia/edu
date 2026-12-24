# Case study 1: MCP Tool Ambiguity in Codebase Exploration

An agent helps engineers explore a codebase they don't know, with three search tools: `search_codebase`, `grep_files` and `find_references`. Each had a one-line description, so a question about the uses of a class went to the text search and came back full of comments and texts in quotes. This project rewrites the three descriptions, runs the tools on a small sample codebase, and counts what comes back before and after.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies4/1-search-tools` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API), `claude-agent-sdk` (the same agent in the Claude Agent SDK) and `mcp` (the MCP server with the three tools). The scripted run needs none of them.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m agent.explore`.
6. Run the tests: `python -m unittest` (offline, no key). One of them starts the MCP server's code and is skipped when `mcp` isn't installed.
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m agent.explore --live`. It asks five questions twice, before and after: about 25 calls. `python -m agent.sdk_agent --live "Which files use the config module?"` asks one question of your own through the Agent SDK. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to use the three tools in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)). Then run `claude` in this folder, accept the server `code-search`, and type `/explore UserService`.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
1-search-tools/
├── .claude/
│   ├── settings.json          Claude Code: tests and the three tools don't ask; no Read of .env
│   └── skills/
│       └── explore/
│           └── SKILL.md       /explore UserService: one question that needs all three tools
├── agent/                     the exploring agent
│   ├── explore.py             the program: five questions, with the old and the new descriptions
│   ├── loop.py                the agent loop; keeps which tools were called and what came back
│   ├── sdk_agent.py           the same agent in the Claude Agent SDK, only with --live
│   └── README.md
├── codebase/                  the code the tools search in; nothing here is run
│   ├── teamcal/               a small team calendar: 11 Python files and settings.toml
│   └── README.md
├── demo/
│   ├── scripted_claude.py     a stand-in for Claude that reads the descriptions it is sent
│   └── README.md
├── evals/                     how good was a search?
│   ├── noise.py               what each match really is: a use, a comment, a text, a longer name
│   ├── questions.json         five questions, each with its right tool and right places
│   └── README.md
├── mcp_server/                the three search tools
│   ├── tool_descriptions.py   the three definitions, BEFORE and AFTER
│   ├── search_tools.py        the code behind the tools: runs a call, returns matches or an error
│   ├── code_index.py          reads the parsed code: definitions, imports and uses
│   ├── server.py              the MCP server: offers the tools with the AFTER descriptions
│   └── README.md
├── tests/
│   ├── test_descriptions.py   nine tests of the words, the picks and the count
│   ├── test_search_tools.py   nine tests: every claim in a description is true
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── .mcp.json                  registers the MCP server for Claude Code and the Agent SDK
├── CLAUDE.md                  Claude Code reads it first: the rule for whoever edits a description
├── claude_env.py              scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           the three packages for real Claude
└── README.md                  this file
```

## How it works

```
"Find all places where the UserService class is used."

one line each:  "Greps for text patterns in files" / "Finds references to a symbol"
                -> grep_files       17 matches: 6 uses, 11 others, and 2 uses are missing
in full:        "Use it to find where a name is USED ..." / "DO NOT use it for: ..."
                -> find_references  8 matches: all 8 uses, nothing else

agent/explore.py -> agent/loop.py -> Claude picks a tool by mcp_server/tool_descriptions.py
                                       |
                                       v
                    mcp_server/search_tools.py -> codebase/teamcal/ -> matches
                                       |
                                       v
                    evals/noise.py and evals/questions.json: what are they, and which are missing?
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| Before: minimal tool descriptions | `BEFORE` in `mcp_server/tool_descriptions.py` | 1 |
| The problem: noisy results with false positives | `evals/noise.py` says what each match is | 2 |
| After: detailed tool descriptions | `AFTER` in `mcp_server/tool_descriptions.py` | 3 |
| Improvements: purpose, input and output, examples, boundaries | The same five labels in every new description; `tests/test_descriptions.py` checks them | – |
| Result: the question goes to `find_references` | `agent/explore.py`, with `mcp_server/code_index.py` for the search itself | 4, 5, 6 |
| File structure: what registers, describes and uses the tools | `.mcp.json`, `mcp_server/server.py`, `.claude/skills/explore/SKILL.md` | – |

**Remember:** Claude picks a tool by its description. Say what the tool is for and when another one is right, before you build anything around it.

## Which question goes where

| Question | Tool | Why not the others |
| --- | --- | --- |
| Where is it defined? | `search_codebase` | A text search returns every mention, and `find_references` leaves the definition out |
| Who imports, calls or extends it? | `find_references` | A text search adds noise, and misses `People(db)` after `import UserService as People` |
| Which file holds this message, comment or setting? | `grep_files` | The other two read names in Python code only |
| Who calls this method? | `grep_files` | The code does not say which class an object has. `find_references` answers with an error that says so |

## Where this project differs from the case study

- The case study writes the definitions in `~/.mcp/tools_config.py`. Claude Code and the Agent SDK don't read that file. They ask a running server for its tools, so here the definitions are part of the server: `mcp_server/tool_descriptions.py`.
- Two of the case study's new descriptions claim the same question: who imports a module is an example for `search_codebase` and for `find_references`. Here an import is a use, so it belongs to `find_references` only.
- The case study's list of files has a rule for picking a search tool (`rules/symbol-search.md`). It is left out: it would say the same thing twice, and only Claude Code would read it.
- The case study lists a command `/explore` and a skill `codebase-analysis`. Here one skill, `/explore`, does both jobs. A file `.claude/commands/explore.md` still works too.
- The case study keeps notes of an exploration in a `tasks/` folder. This project keeps none. Claude Code saves each session by itself, in `~/.claude/projects/<project>/<session-id>.jsonl`.

## What the numbers mean

- The matches are real: the tools run on `codebase/teamcal/`, and `evals/questions.json` lists the right places, found by reading the code. The picks are scripted, by the three small rules in `demo/scripted_claude.py`.
- With `--live`, Claude also reads the tools' names, so it may pick right with one line too. It may also leave out the comments by itself. But it has to read all 17 lines for that, and the two uses under another name are not among them: it would have to search again, for `People`.
- Five questions are too few for a percentage. For your own tools, use many real questions and run each one several times.
- The new descriptions are longer, and they go with every request. That is the price of the fix.

## In Claude Code and the Agent SDK

- `.mcp.json` names the server and the command that starts it. The descriptions are not in there: the client gets them from the server (`tools/list`).
- `"alwaysLoad": true` matters here. By default Claude Code and the Agent SDK show Claude only the names of MCP tools and the server's `instructions`, and Claude reads a description after it has searched for the tool ([tool search](https://code.claude.com/docs/en/mcp#scale-with-mcp-tool-search)). For three tools it is simpler to load the descriptions from the start.
- Claude Code starts the server with `python`. If your computer only has `python3`, type `export SEARCH_PYTHON=python3` before `claude`. If you made a virtual environment, activate it first.
- `.claude/skills/explore/SKILL.md` is `/explore <name>`. It says what to find out, and leaves the choice of the tool to the descriptions.
- `CLAUDE.md` loads at the start of every session: the rule for whoever changes a description.
- `.claude/settings.json` lets the three tools, the tests and the scripted run go without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
