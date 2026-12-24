# extraction · One report in, a checked record out

| File | Exam page | What it does |
| --- | --- | --- |
| `pipeline.py` | C6.2 | The program: the request to Claude, the retry loop, and the four reports before and after |
| `prompts.py` | C6.2 | The system prompt, the first request, and `feedback()`, the text of the error |

What the second request holds:

```
1  user       the report, and "extract the figures"         the document
2  assistant  extract_financial_data(netIncome: 1500000)    the failed record
3  user       tool_result, is_error: true                   the exact error
```

Message 3 for report FR-101:

```
This record failed our checks and was not saved.

What is wrong:
- totalRevenue - totalExpenses = 2,000,000, but netIncome is 1,500,000

Lines of the report to read again:
Total Revenue:              $5,000,000    $4,200,000
Less: Operating Expenses:   $3,000,000    $2,700,000
Net Income:                 $2,000,000    $1,500,000

Read the report again, correct what was misread and call extract_financial_data with the whole record. If the
report really prints these figures, send them unchanged and name the conflict in flags.
```

The message doesn't say which of the three figures is wrong, because the code can't know. The last sentence gives Claude an
honest way out: without it, the easiest answer to "the sum is wrong" is a changed figure.

| `tool_choice` | What Claude may do | Which models accept it |
| --- | --- | --- |
| `auto` | Call the tool, or answer in text | All |
| `{"type": "tool", "name": "extract_financial_data"}` | It has to call this tool (the exam's answer when there is one tool for the job) | Claude Opus 5, Haiku 5.5 and others; Opus 5.6, Opus 5.5, Sonnet 5.6 and Sonnet 5.5 answer with a 400 error |

With `auto` a reply can come without a call. Then `ask()` asks once more, in a new message at the end.

**Remember:** the document, the failed record, the exact error. A retry without one of them is a guess.
