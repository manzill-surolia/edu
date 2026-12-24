# examples · Task 4.2: a few hard choices, with the reason

| File | Exam page | What it does |
| --- | --- | --- |
| `example_desk.py` | D4.2 | The program. Three kinds of work, each with the words alone and with examples behind them |
| `invoices.md` | D4.2 | Three invoices in hard layouts, each with its record |
| `reviews.md` | D4.2 | Three changes: an error nobody hears of, one that the caller deals with, one that turns into an answer |
| `questions.md` | D4.2 | Three questions, each with the tool to call first |
| `prompt.py` | D4.2 | `with_examples()` puts a file behind an instruction, `gaps()` finds an example without a reason, `borrowed()` finds copied lines |
| `request.py` | D4.2 | The two instructions, the shape of a record, the three tools, and how a reply is read |

```
instruction + examples/*.md --> system prompt --+
today's document -------------> message --------+--> Claude --> a record

a record --> is a value missing?        yes ------------> a person
         --> is it on the list already? the same -------> a copy, not added again
                                        another value --> a person
                                        no -------------> the pay list
         --> what did a person read?    every field that is wrong is counted
```

| The words leave open | The example shows |
| --- | --- |
| Which of four dates is the invoice's | The day it was written, not the day of the mail, the delivery or the payment |
| Is 05.02. in February or in May? | 23.01. is on the same page, so the day comes first |
| Is a date with letters in it readable? | Yes, between digits an O is a 0. Null would be wrong |
| Is a function without a `try` a problem? | Follow the error: a problem only if no person hears of it |
| "Did we pay ...?" sounds like a check. Which tool? | The ledger alone knows. `compare_sources` needs two sources that disagree |

What is still wrong: Quick Courier's total. A deposit was paid, and no example shows one. That is the next example to write. Its
date is right, although no example has its layout: the reason in the mail's example fits it too. Both come from the scripted
replies in `demo/`. How far a reason really carries over, only a `--live` run on more documents can show.

- **How to pick an example:** run the comparison, take the field and the layout that go wrong, and show one such case with its
  reason. A layout that is read well already needs none.
- **Take it from another case than the ones you compare on.** `borrowed()` looks for lines that are in both, and a test runs it
  on all three files.
- **How many?** The exam's answer is 2 to 4. The docs say 3 to 5 for best results
  ([Use examples effectively](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices#use-examples-effectively)).
  Both mean a few that differ, not many that are alike.
- **Rules first.** The review keeps `criteria/rules.md`, and the tools have clear descriptions. Examples come behind them, for
  the cases that stay uneven.
- **An example is a guide, not a guarantee.** The pay list still checks every record in code.
- **Where they are kept:** in files, so a new example needs no change in the code. The library page also shows them in
  `.claude/rules/`. Claude Code loads that folder, a program that calls the API doesn't.

**Remember:** the answer in an example fits one case. The reason fits the next one too.
