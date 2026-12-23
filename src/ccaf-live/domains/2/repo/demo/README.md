# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `desk_questions.py` | `descriptions/document_desk.py` and the tests |
| `payout_requests.py` | `errors/payout_desk.py` and the tests |
| `event_report.py` | `roles/event_desk.py` and the tests |
| `server_sessions.py` | `servers/server_desk.py` and the tests |
| `portal_jobs.py` | `builtin/portal_desk.py` and the tests |

`desk_questions.py` holds six questions, each labelled with the tool that fits and with words that have to come back. Its
stand-in for Claude is a function: it gets each request that the code sends and picks a tool by counting words.

| What it finds in the request | What it does |
| --- | --- |
| A word of the question in a tool's PURPOSE or USE WHEN (with an old tool: in its one sentence) | One point for that tool |
| A word in the system prompt that a tool's name begins with | Two points for that tool |
| Two tools with the same points, or no points at all | Takes the one that comes first in the list: a guess |

`payout_requests.py` holds four customers' messages, two more for the choice of the team, and six failures labelled with their
category. Its stand-in reads the fields of the last tool result:

| What it finds in the result | What it does |
| --- | --- |
| An error without a category | Gives the request to a person: it can't know anything better |
| `validation` | Corrects the day, or asks the customer |
| `business` | Tells the customer the `user_message`, and waits for the next message |
| `permission`, `transient` or `unknown` | Calls `escalate_request` |

`event_report.py` holds the claim form and what the old writer gets from its colleagues. Its stand-in plays all three agents. It does
what its list of tools allows, and makes these slips on purpose:

| The slip | What the code does |
| --- | --- |
| The researcher first answers in text | Asks again, in the same conversation |
| It opens a page before the event is recorded | Refuses, and names `record_event` |
| It copies 7 hours 10 minutes as 7 hours 30 minutes | `verify_fact` says no, and shows what the page says |
| The writer files its draft before it has checked a figure | Refuses, and lists the figures |

`server_sessions.py` holds three developers with their variables, two questions and ten new claims, each labelled with the right answer.
`start()` stands in for starting a server: our own answers with its real tools, GitHub's and the old ones are pretend. The stand-in for Claude:

| What it finds in the request | What it does |
| --- | --- |
| A tool for coverage terms, and claims to compare | One look-up per claim |
| The catalog in the message | Takes the limits from there, and calls nothing |
| No tools at all | Says that it can't look into a policy |

`portal_jobs.py` holds a question, an issue and a small wish about the claims portal, with the right steps and the files that use a function.
Its stand-in follows the rules that stand in the prompt, and takes every name and path out of the results:

| What it finds in the request | What it does |
| --- | --- |
| "open every file" | Reads all files, then answers |
| "search once" | Takes the first search for the full list, and changes the function that others use too |
| The new rules | Follows the calls, and searches for every other name of a function before it changes something |
| An Edit that was refused | Takes the line above along; for one of three equal slips it reads the file and writes it back |

With `--live`, `claude_env.get_client()` ignores these functions and returns the real client.

**Remember:** this is not how Claude chooses. It shows that the words and fields the code sends change what can happen next.
