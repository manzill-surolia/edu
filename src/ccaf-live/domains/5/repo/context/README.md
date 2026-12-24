# context · Task 5.1: long work that keeps its facts

| File | What it does |
| --- | --- |
| `long_case.py` | The program. `LongCase` is one customer's case over many messages and days |
| `case_facts.py` | `trim()` cuts a look-up to the fields that are needed. `CaseFacts` copies exact values and writes the block |
| `findings.py` | Investigators that return short fields, the check of what they return, and one overview for the planner |
| `page_notes.py` | A contract read page by page. Code writes the page number of every note. Under the answer it adds what a person has to check: a page that was not read, or a quote that is not in its clause |
| `tool_budget.py` | `fit_tools()` counts how many tokens the tool definitions take of a request, with the token counting endpoint (a guess without a key), and gives the conversation only the tools of its job: 5 of the assistant's 18 |
| `old_case.py` | The same three jobs before, each with everything in one long request |

```
tool result, 40 fields --> CaseFacts.after_tool() copies the exact values --+
        |                                                                   |
        +--> trim(): 8 fields --> the conversation                          |
                                       |                                    v
                                       +--> request: history | <case_facts> | the customer's question
```

| The job | Everything in one request | What the code does now |
| --- | --- | --- |
| Twelve messages, three disputes | The amounts stand in the middle; the answer has none of them | Cuts each look-up and puts a facts block above every question |
| A complaint with five issues | Five full reports; the plan gives general advice | Asks for cause, evidence, action, source and severity, and checks them |
| A contract of six pages | Clauses are named with the wrong page | One page per request, plus notes; code writes the page down |

## Where the block stands

Models read the start and the end of a long input best. Many examples put the facts at the start of every request, and so does the
library page of this task. That works when the program builds each request anew. Here the conversation holds Claude's own
replies, and newer models can refuse a request in which something before them was changed. So the changing block goes to the end,
right above the question. On the next day it stands at the start, because the new conversation has nothing else yet.

The block is sent with every message, also when nothing in it is new. A few hundred characters keep it close to the question.
Otherwise it would move to the middle as well.

## What the tools take

Every tool's name, description and schema go with every request, and the API adds its own tool-use prompt when there are
tools. `fit_tools()` counts the same request with and without them; the difference is what they take. The support conversation
gets the desk's five tools, picked once: tools stand at the start of a request, so with prompt caching on (this project leaves it off) a new list would throw away the cached part.

## What a new day loses

`next_day()` keeps the disputes and drops the rest of the conversation. What else was talked about is gone, and Claude looks it up again if
the customer asks. If something else has to last, give it a place in `CaseFacts`.

## What the API can do itself

Two features, both in beta, make a long conversation shorter on the server: [compaction](https://platform.claude.com/docs/en/build-with-claude/compaction)
replaces older parts by a summary, and [context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing) clears old tool results.
They make room. A summary can still lose an amount, so the facts block is needed with them too.

**Remember:** a larger context window holds more, but it does not make Claude read the middle better.
