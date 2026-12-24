# Case study 3: Agentic Loop Control Flow in Codebase Exploration

An agent helps engineers find their way in a codebase they don't know. Asked to trace the login from its endpoint to the database, it sometimes searched on until its iteration cap, and sometimes returned half of the trace. Both bugs had one cause: its loop guessed from Claude's words when the work was done. This project keeps the old loop to show both bugs, and has a new one that reads `stop_reason`.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies4/3-explorer-loop` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API) and `claude-agent-sdk` (the same agent in the Claude Agent SDK). The scripted run needs neither.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m agent.explorer`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m agent.explorer --live`. It asks one question and runs the new loop only, with at most 40 requests. Add a question of your own about the sample code: `python -m agent.explorer --live "Where is a booking saved?"`. `python -m agent.sdk_agent --live` does the same with the Claude Agent SDK. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
3-explorer-loop/
├── .claude/
│   ├── rules/
│   │   └── codebase-exploration.md  how to explore: the agent's prompt, and a rule
│   └── settings.json          Claude Code: tests and the scripted run don't ask; no Read of .env
├── agent/                     the exploring agent
│   ├── explorer.py            the program: the new loop, ended by stop_reason
│   ├── normalizer.py          cuts long results, and says what is missing
│   ├── prompts.py             reads the system prompt from .claude/rules/
│   ├── sdk_agent.py           the same agent in the Claude Agent SDK, only with --live
│   ├── tools.py               Grep, Glob and Read: definitions and code
│   └── README.md
├── before/
│   ├── explorer.py            the two old loops, with their four bugs
│   └── README.md
├── codebase/                  the code that the agent explores; this project never runs it
│   ├── boxoffice/             a theatre's web app: 15 Python files, its README and schema.sql
│   └── README.md
├── demo/
│   ├── scripted_claude.py     a stand-in for Claude: one exploration in three wordings
│   └── README.md
├── evals/                     how much of the login flow did a run find?
│   ├── flow_check.py          compares a run with the six steps of the flow
│   ├── login_flow.json        the six steps, found by reading the code
│   └── README.md
├── tests/
│   ├── test_explorer.py       thirteen tests of the new loop and the old ones
│   ├── test_normalizer.py     seven tests: what is cut, and how to get it back
│   ├── test_tools.py          eight tests of the tools, the prompt and the six steps
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── CLAUDE.md                  Claude Code reads it first: the rules for whoever edits the loop
├── claude_env.py              scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           the two packages for --live
└── README.md                  this file
```

## How it works

```
BEFORE   Claude's reply -> is "summary" in the text?
           yes -> return it         "Summary so far ..." + 3 file requests: 2 of 6 steps found
           no  -> run the tools, or send "Continue."
                                    the full answer has no such word: more searches, up to the cap

AFTER    Claude's reply -> stop_reason?
           tool_use -> run EVERY call -> cut long results -> add reply and results -> next round
           end_turn -> return the text
           other    -> UNFINISHED, with the reason
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| Before: flawed loop control, bugs 1 to 4 | `before/explorer.py`; steps 1 and 2 of the run | 1, 2 |
| After, fix 1: check `stop_reason` | Steps 3 and 7 in `agent/explorer.py` | 3, 7 |
| After: run every requested tool | Step 4 in `agent/explorer.py`; the tools are in `agent/tools.py` | 4 |
| After: normalize the tool output | Step 5 in `agent/normalizer.py` | 5 |
| After, fix 2: append to the conversation | Step 6 in `agent/explorer.py` | 6 |
| After: no iteration cap that decides | Step 8 in `agent/explorer.py`: a safety net | 8 |
| Test cases | `tests/test_explorer.py`, `tests/test_normalizer.py` | – |
| File structure: configuration and rules | `CLAUDE.md`, `.claude/rules/codebase-exploration.md` | – |

**Remember:** don't read Claude's text to find out if it is done. `stop_reason` says it, in every reply.

## What ends a run

| `stop_reason` | What the loop does |
| --- | --- |
| `tool_use` | Runs every call, sends one result for each, and goes on. Text beside the calls changes nothing |
| `end_turn`, with a text | Returns the text as the answer |
| `end_turn`, without a text | Reports the run as unfinished. It can happen after a tool result |
| `max_tokens` | Reports it as unfinished: the reply was cut off. No tool of such a reply runs |
| `refusal`, or any other value | Reports it as unfinished, with the reason |
| none: 40 rounds are over | Reports it as unfinished. The number protects the budget; it doesn't say that the work is done |

`end_turn` says that Claude has finished its turn. It doesn't say that the answer is right. For that you need a check of
the result: here `evals/flow_check.py` compares it with six steps that were found by reading the code.

## Where this project differs from the case study

- The case study has four bugs in one loop. Here they are in two loops, so that each run shows one of them. Without the word, and without a tool call, the first loop here sends "Continue."; that is how a finished exploration goes on to the cap. The case study's loop returns such a reply. This is its bug 3, and the second loop here has it.
- The case study's new loop has no limit at all. This one has a safety net of 40 rounds: if a tool fails every time, for example, somebody has to stop. The run is then unfinished, never an answer.
- For any other `stop_reason` the case study raises an error. Here the run comes back as unfinished, with the text it has, because half a trace can still help if it is marked.
- The case study cuts long results without naming what is gone. The sizes are the same here (50 and 10 lines of a file, 20 matches), but the result says what is missing and which call shows it. In the run, `find_by_email()` stands in the part of `accounts/users.py` that is cut.
- The case study changes the prompt together with the loop. Here all loops have the same prompt, so the loop is the only difference. The prompt also doesn't say "always continue": it asks Claude to name what it couldn't find.
- The tools have the names of Claude Code's built-in ones. Write and Bash are left out, because exploring needs neither.
- The case study puts `CLAUDE.md` into `.claude/`. Claude Code reads it there too. The Claude API reads neither file, so `agent/prompts.py` sends the text of the rule.

## In the Agent SDK and Claude Code

- `agent/sdk_agent.py` gives the Agent SDK the real Grep, Glob and Read. The SDK runs the loop. You still read how it ended: `subtype`, `is_error` and `stop_reason` of the `ResultMessage`. At `max_turns` the subtype is `error_max_turns`, and there is no answer.
- On Mac, Linux and WSL, Claude Code leaves Grep and Glob out unless you name them, as `tools=["Grep", "Glob", "Read"]` does here. Without that, Claude runs `grep` and `find` with Bash ([tools reference](https://code.claude.com/docs/en/tools-reference#glob-tool-behavior)). The choice stays the same: contents or names.
- `permission_mode="dontAsk"` with `cwd` lets the agent read inside `codebase/boxoffice/` only.
- In Claude Code, `CLAUDE.md` loads at the start of every session. The rule loads when Claude reads a file in `codebase/`. Ask "Trace the authentication flow from login endpoint to database in codebase/boxoffice" and compare the answer with `evals/login_flow.json`.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.

## What the run proves

- The replies are scripted. They show what each loop does with the same reply. They don't show how often Claude writes "summary" too early, or how well it explores.
- The searches are real: the tools run on `codebase/boxoffice/`, and the scripted answer names only functions that came back in a result. If a loop drops a result, a step is missing.
