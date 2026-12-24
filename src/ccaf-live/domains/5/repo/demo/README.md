# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `long_day.py` | `context/long_case.py`, `context/old_case.py` and the tests |
| `morning_queue.py` | `escalation/support_desk.py`, `escalation/old_desk.py` and the tests |
| `rate_market.py` | `errors/market_report.py`, `errors/old_report.py` and the tests |
| `double_order.py` | `exploration/find_cause.py`, `exploration/old_session.py` and the tests |
| `loan_day.py` | `review/review_day.py` and the tests |
| `board_day.py` | `provenance/board_report.py`, `provenance/old_synthesis.py` and the tests |

`long_day.py` holds Elena Marsh's messages and one function that plays every role. The system prompt of a request tells it which
one. It reads the first and the last 1,500 characters of a request closely and doesn't notice what stands between them, so it depends
on the code how much it knows. It makes one slip on purpose: an investigator names a log entry that doesn't exist.

Real models read far more than that, and how much they miss in the middle differs from model to model. The small number
only makes the effect visible with short texts.

`morning_queue.py` holds three conversations of one morning and `set_up()`, which puts the bank into the state of that day. Its
Claude decides from the tools' results. It makes two early calls on purpose: it asks for a change before it is certain who is
writing, and it tries the rate of another bank with the tool for corrections. The Claude of the old desk takes the oldest customer
and is very sure about it.

`rate_market.py` holds a question with four areas and `set_up()`, which plans the trouble: the portal is down once, and one chapter
never arrives. Its Claude plays the coordinator, the three subagents and the synthesis, for the new report and the old one. It makes one slip on
purpose: a query with an operator that the portal doesn't know.

`double_order.py` holds the case of the double order and the three questions on the way to its cause. Its Claude plays the coordinator,
the explorers and the old session. It skims the middle of a long request, as in `long_day.py`, and answers in general words when the
lines that count stand there. It makes one slip on purpose: a finding with a made-up line. For `CRASH` the connection breaks off once.

`loan_day.py` reads one loan form in each request. It takes what the text says, and its confidence follows from the text: lower for a
name it doesn't know, a hidden digit, or an amount whose digits and words don't agree. It can't notice a digit that the scanner has
misread, and it is sure of that value. It also holds the number of forms for a `--live` run.

`board_day.py` holds the four questions of the board. Its Claude takes a figure, its sentence and its date out of a paper's text, and writes the
report from the findings in its request. It makes two slips on purpose: it shortens a quote, and its first draft has the average of two
figures that don't agree. The Claude of the old report gets numbers without a source, so an average is all that it can make of them.

With `--live`, `claude_env.get_client()` ignores these functions and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
