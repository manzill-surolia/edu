# validation · Task 4.4: the exact error goes back, and only when it can help

| File | What it does |
| --- | --- |
| `check_desk.py` | The program. `read_post()` records and checks today's documents, `file_checked()` says where each one goes |
| `checks.py` | `check()` holds a record against itself and against its document, `evidence()` looks for a missing value there |
| `retry.py` | One conversation per document. The error goes back as the result of the failed call, once |
| `tools.py` | The tool of Task 4.3 with `due_date`, `conflict_detected` and `conflicting_values`, and two tools for an invoice read by page |
| `passes.py` | An invoice read page by page: code gives each delivery an id, and each credit names one |
| `dismissals.py` | Reviews whose findings name a `detected_pattern`, and the count of what the team dismissed, by pattern |
| `old_desk.py` | The desk before: any error, and the same question again |

```
record --> check()
  nothing found -----------------------------> the pay list
  a field is empty, and the document has none -> it stays empty, that is no error
  an error that a second look can end
     --> tool_result, is_error, the exact error --> Claude --> check() again
           nothing found --------------------> the pay list
           still wrong ----------------------> a person, with the error
  conflict_detected, or two values listed ---> a person, with both values
```

| What is wrong | In the run | Ask again? |
| --- | --- | --- |
| A value was misread | `04.03.2026` became April 3, but the invoice is due on March 18 | Yes, with both dates |
| A value was overlooked | BF-61 has no lines, and its mail names three amounts | Yes, with the three amounts |
| The document doesn't have it | HP-4417-mail names only the total | No. Empty is the right answer |
| The document disagrees with itself | LC-310: total $421.00, lines $412.00 | Once, because it could be misread. Then a person gets both values |
| A link leads nowhere | A credit is for "March 9" instead of `D2` | Yes, with the list of ids |

- **What about a wrong format?** On the library page a date comes back as 05/15/2024. The tool here is strict, and
  `"format": "date"` holds every date to YYYY-MM-DD, so that mistake can't come back. What is left is the right form with the
  wrong date. With a tool that isn't strict, check the form in code and send the error back in the same way.
- **Every value must be in the document.** An error is easy to end by changing a number until the sum is right. The message tells
  Claude not to do it, and `unprinted()` checks it: amounts, dates, names and numbers have to be there. On an invoice read page by
  page it looks at the first page, which names the supplier, the number and the date for all of them.
- **What these checks can't see:** a value that is in the document, but in the wrong field. The day of the delivery passes as the
  invoice date. One line of a table, read as the whole invoice, passes too. Only a person who looks at samples finds these.
- **They are strict with scans.** In HP-4417-scan the digits are partly letters, so a right record fails, is asked for again and
  goes to a person.
- **Why only one retry?** The library page also stops after a second try: a small, fixed limit. If the exact
  error didn't help, the next try has nothing new either.
- **Why not go by a confidence?** It can be high for a wrong value, and it doesn't show the other one. `conflict_detected` with both
  values does.
- **The conversation only grows.** `system`, `tools` and the earlier messages stay as they were. Claude Opus 5.6 and other new models
  answer a changed beginning with a 400 error
  ([Prefix checks](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks)).
- **Ids:** two short pages would fit in one request. A long report has to be read in parts, and there each part knows only what
  its request says. An enum with today's ids in the schema would also keep out a wrong one. But then every invoice has a schema
  of its own, and the API has to compile each one first. So code checks the id.
- **From a retry to a better prompt:** `store.CHECKS` holds the pattern of each finding. If `date_order` comes back every day, add an
  example (`examples/invoices.md` has one for such dates) or a better description in the tool.
- **The same loop for reviews (steps 8 and 9):** `dismissals.py` adds `detected_pattern`, an enum of code constructs, to every
  finding of a review, and holds the findings against `backend/decisions.py`. With the prompt from before the rules, all 3
  `naming` findings were dismissed and all 3 `silent_skip` ones were problems: so the first rule leaves out names and keeps
  the silent skips. `criteria/rules.md` has that rule now, `names_and_layout`. The counts come from the scripted replies.

The scripted Claude makes these mistakes on purpose. With `--live` Claude may read all five documents right the first time, and then
nothing is asked again.

**Remember:** ask again only with something new to say, and only for something that is in the document.
