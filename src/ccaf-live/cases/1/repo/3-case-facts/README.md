# Case study 3: Context Management & Error Propagation

A support agent works on two issues of one customer: a late order and an overcharge. The conversation gets long, so older messages are replaced by a short recap, and the last reply loses the exact amount, the new order status and who did what. This project keeps those values in a case-facts block: code copies them from each tool result, sends them with every request, and checks the last reply against them.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies1/3-case-facts` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API). The scripted run doesn't need it.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m agent.conversation`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m agent.conversation --live`. It plays the conversation twice, before and after the fix: about 20 calls. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
3-case-facts/
├── .claude/
│   └── settings.json          Claude Code: tests and the scripted run don't ask; no Read of .env
├── agent/                     the support agent
│   ├── conversation.py        the program: the loop, with the facts in every request
│   ├── history.py             replaces old messages with a recap: here values get lost
│   ├── prompts.py             the job, the rule for the facts, the recap's instructions
│   └── README.md
├── backend/
│   ├── store.py               pretend shop: 2 orders, card charges, refunds, tickets
│   └── README.md
├── demo/
│   ├── two_issues.py          John's three messages and the scripted Claude replies
│   └── README.md
├── facts/                     what the conversation must not lose
│   ├── case_facts.py          copies amounts, statuses and actions from each result
│   ├── closing.py             checks the last reply; writes a summary when it fails
│   └── README.md
├── mcp_server/
│   ├── tools.py               the five tool definitions and the code behind them
│   └── README.md
├── tests/
│   ├── test_case_facts.py     fifteen tests of the rule: python -m unittest
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── CLAUDE.md                  Claude Code reads it first: the rules for editing the facts
├── claude_env.py              scripted replies or real Claude (--live); sets the model
├── explain.py                 prints the # lines above each step of a run
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           the one package for --live
└── README.md                  this file
```

## How it works

```
before:  tool results -> history -> recap -> recap of the recap -> "We've looked into both issues"

after:   tool result -> facts/case_facts.py (code copies the exact values)
                              |
                              v
         every request = case facts + recap + newest messages -> Claude
                              |
                              v
         last reply -> facts/closing.py: same values? --yes--> the customer
                                              |
                                              no --> a summary written from the facts --> the customer
```

| Lost in the case study | In the facts block | Copied from |
| --- | --- | --- |
| The exact overcharge | `O-12345 overcharge: $47.50` | the result of `check_billing` |
| The status that changed | `O-12345 status: in transit (was shipped)` | the second result of `lookup_order` |
| Who did what | `automated: R-001, ...` and `escalated: H-001, ...` | the results of `process_refund` and `escalate_to_human` |

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| Where exact values get lost: the recap | `condense()` in `agent/history.py` | 1 |
| 1. The structure of the case facts | `KEEP`, `Fact` and `Action` in `facts/case_facts.py` | 5 |
| 2. Facts taken out of each result inside the loop | `after_tool()` in `facts/case_facts.py`, called by `use_tool()` in `agent/conversation.py`; `new_facts()` there sends the block | 2, 3, 4, 6 |
| 3. The last summary, with the facts in it | `facts/closing.py` | 7, 8 |

**Remember:** condense the talk, never the values. Code copies them from tool results, and they go with every request.

## How a small error travels

The title says "error propagation": something lost or wrong early on is still lost or wrong in the last reply.

| What happens early | Without the facts | With the facts |
| --- | --- | --- |
| The first recap leaves out $47.50 | The next recap is made from that recap, so the amount can't come back | The amount was never only in the history |
| A person changes the order meanwhile | Claude may repeat the old status | The next look-up replaces the value and keeps the old one as "was" |
| The billing system doesn't answer | "Could not check" may end as "nothing was wrong" | A `NOT DONE` line stays until the same call works, and the last reply can't hide it |

## Where this project differs from the case study

- The case study writes the facts into the system prompt before every request. Newer models, such as Claude Opus 5.6, can refuse that. The messages you send back hold Claude's thinking, and that thinking is valid only while everything before it stays the same. After a change in the system prompt the request gets a 400 error ([prefix checks](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks)). So here the system prompt stays the same, and a changed facts block is added at the end of the messages. Prompt caching needs that too.
- That place has a weak side: text right after a tool result can make Claude end its turn with an empty reply ([stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)). `send()` doesn't give the customer an empty reply; it asks Claude to continue.
- The case study takes the refund's amount from the call. Here it comes from the result: what was asked for isn't always what was paid.
- The case study always sends the summary that code writes. Here Claude writes the last reply, and the summary is used when that reply fails the check.
- A fact names its tool instead of a time, so every run prints the same.

## What the scripted run proves

- It proves what the code does: which values are in each request, and which reply goes out. The two vague recaps are scripted. With `--live` a recap may keep the amount. The point is that nothing makes sure it does.
- The case study reports 30% lost amounts before and 0% after. This project can't confirm those numbers.
- The check compares amounts, ids, dates written like 2026-06-18, and the status. A date in words ("June 18") goes through unchecked, and it can't tell whether a sentence about a value is right.

## The same in the Claude Agent SDK

The SDK runs the loop and condenses a long conversation by itself ([compaction](https://code.claude.com/docs/en/agent-sdk/agent-loop#automatic-compaction)), so the same problem is there without any code of yours.

| Here | In the Agent SDK |
| --- | --- |
| `condense()` in `agent/history.py` | Automatic compaction |
| `after_tool()` after each call | A `PostToolUse` hook, and a `PostToolUseFailure` hook for failed calls. The event has the same fields |
| The block after the tool results | `additionalContext` in that hook's answer |
| The block at the start of the customer's message | `additionalContext` from a `UserPromptSubmit` hook |

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and the rules for the facts.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
