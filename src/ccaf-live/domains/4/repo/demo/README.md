# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `review_day.py` | `criteria/review_desk.py`, `criteria/old_desk.py` and the tests |
| `example_day.py` | `examples/example_desk.py` and the tests |
| `record_day.py` | `extraction/record_desk.py` and the tests |
| `check_day.py` | `validation/check_desk.py`, `validation/old_desk.py` and the tests |
| `batch_day.py` | `batches/batch_desk.py`, `batches/old_desk.py` and the tests |
| `pass_day.py` | `review/pass_desk.py`, `review/old_desk.py` and the tests |

`review_day.py` holds 18 remarks about PR-61 to PR-66, and one function that decides from the request which of them it
makes. A remark is left out when the system prompt has the name that covers it. The remark about the open database comes only
when the schema has the category `resource`. The levels are the team's only when the prompt defines them. So if you delete a
name from `criteria/rules.md`, its remarks come back in the next run.

`example_day.py` holds two answers for every document, remark and question. It gives the better one when the system prompt has
the example it needs, which it knows by its `shows` text. So if you delete an example, its mistakes come back. Change the
`shows` text only together with this file.

`record_day.py` knows what five documents say, and fills in the fields that the schema has. A value that the document lacks is
null where the schema allows it, else a made-up word. So if you close a field in `extraction/tools.py`, or take "other" out of
the enum, the mistake is back in the next run.

`check_day.py` gives a first answer with a mistake for four of the records, and repairs it only when the conversation holds an error
that names it. So if you shorten the error in `validation/checks.py` to "wrong date", the date stays wrong. The third request of
the old desk says "Fill in every value" twice. Then it makes up two amounts for the mail, and they add up to the total.

`batch_day.py` is a stand-in for the API itself, because a batch needs more than replies: an id, a state and two times. The answers
come from `check_day.py` and `review_day.py`. A document of more than 800 characters is too long for it, one request meets a server
error, and the results come back with the shortest request first. So if you raise `MOST` to 2000, PF-9060 goes through whole.

`pass_day.py` holds nine remarks about PR-68. It makes a remark only if the request holds the files it needs. Asked for
everything at once, it looks closely at the first three files only. In a conversation that holds the author's report, it doesn't
question what the report has explained. So if you add that report to the pass per file, three of its findings are gone in the next run.

With `--live`, `claude_env.get_client()` ignores these functions and returns the real client. Only the BEFORE part of
`batches/batch_desk.py` stays with the stand-in.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
