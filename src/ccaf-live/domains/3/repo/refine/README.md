# refine · Task 3.5: iterative refinement

| File | Exam page | What it does |
| --- | --- | --- |
| `next_message.py` | D3.5 | The program. Four jobs, first with words only, then each with the message that fits |
| `cases.py` | D3.5 | What has to come out: 10 customer records, 11 titles, 13 refunds, 6 stories about the stock |
| `check.py` | D3.5 | Runs the code that Claude wrote on every case, and writes the message about the ones that fail |
| `interview.py` | D3.5 | A conversation in which Claude can ask you something before it builds |
| `billing-examples.md` | D3.5 | Three customer records with the exact result, for a request |

The bugs and the facts about the stock are in `backend/store.py`. What Ines and Kofi type, and the scripted Claude, are in
`demo/four_requests.py`. The code that this Claude writes is in `demo/api_code.py`.

```
your message -> Claude writes the file -> check.py runs every case -- all right --> done
     ^                                              |
     +---- input, expected, got: the failing cases -+     after 3 repairs a person reads the code
```

## Which message helps?

| What you see | What you send | Here |
| --- | --- | --- |
| Claude reads your description in another way each time | 2 or 3 pairs of input and output. Each one settles something else | the customer record |
| There are many rules, and you can write down each result | Tests before the code. Then the failing ones, with input, expected and got | the address of a page |
| Two bugs, and both rules read the same field | One message with both rules, and the reason why they belong together | QB-261 and QB-263 |
| A bug that shares nothing with the others | A message of its own | QB-262 |
| You don't know what you have forgotten to say | "Ask me first" | the cache for the stock |

## What a description leaves open

| The words | What they don't say |
| --- | --- |
| "All dates are ISO 8601" | Is 04/03/2021 in March or in April? |
| "Handle missing values gracefully" | Is a missing street `null`, an empty text, or no field at all? |
| "Good for search engines" | Do "C++ for Gardeners" and "C for Gardeners" get one address or two? |
| "Add the tax" | A company pays no tax. Kofi knew, and the message didn't say so |
| "So that the pages get faster" | How old may the number be when somebody pays? |

A fourth sentence can close one of these gaps. An example closes it and shows the form of the result too.

## Do it in the real Claude Code

Start `claude` in this folder. The paths are real, so you can type these lines as they are:

1. **Examples.** `Write billing_record(customer) in src/api/billing/record.py. The results it must give are in
   @refine/billing-examples.md`. The `@` puts the page into your message. Then `python -m refine.check record`.
2. **Tests.** `Write slug(title) in src/api/books/slug.py. The expected results are SLUGS in @refine/cases.py. After each change run
   python -m refine.check slug, and keep going until every case is right.` Claude gets the failures itself, without you in between.
3. **Bugs.** `python -m refine.check refund` shows 7 of 13 cases that fail. Send QB-262 alone, look at what changed, then send the
   other two together. The rules are in `REFUND_BUGS` in `backend/store.py`.
4. **Questions.** `I want a cache for the number of copies in src/api/stock/cache.py. Don't write code yet. Interview me with
   AskUserQuestion about how the number changes, how it is used and what happens when it is wrong.`

To start again, delete the new files in `src/api/` and undo the change in `check.py`.

- The settings let Claude Code run `python -m refine.check` without a question. It runs code that Claude has just written, as every test does.
- They also refuse an edit of `cases.py` and `billing-examples.md`. Otherwise a wrong case could be "repaired" instead of the code.
- For a big feature, let Claude write the answers into a file, for example `SPEC.md`. Then start a new session that builds from it.
- After two corrections that didn't help, type `/clear` and write a better first message. The wrong tries stay in the conversation, and
  Claude reads them again each time.
- With `claude -p` nobody is there to answer, so Claude can't use AskUserQuestion. Put the answers into the request.
- More: [best practices](https://code.claude.com/docs/en/best-practices).

The course's study sheet imports the examples with `@` in CLAUDE.md. That works too, but then every session carries them. Here only the
request that needs them does.

## Four limits

- The cases are only as good as the team's decisions. A wrong expected result gives wrong code that passes.
- `belong_together()` compares the names of fields in the rules. Two bugs can also meet in a database or in the order of two calls. Then
  a person has to see it.
- `check.py` is no sandbox. It refuses most imports and `open`, but it can't stop an endless loop. With `--live` the program shows you each
  version and asks before it runs it.
- The cache lives in one process. With several servers, each one has its own, and a message from the warehouse has to reach all of them.

The scripted Claude shows what the program does with an answer. It is no measure of how often a real Claude needs a second version.

**Remember:** when words were misread twice, stop describing. Show a result, send the failing case, or let Claude ask.
