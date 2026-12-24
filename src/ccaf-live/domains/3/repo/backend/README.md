# backend · The team's pretend systems

| File | What it does |
| --- | --- |
| `github.py` | A pretend GitHub: one pull request with its diff and its comments. It refuses a comment on a line that the diff doesn't show, and moves a comment along with its line |
| `store.py` | The six developers, the 20 standards they agreed on, four tickets, three bugs, what Kofi knows about the stock, and the log of what their sessions loaded. `reset()` empties the log |

| Developer | Works on | Own `~/.claude/CLAUDE.md` |
| --- | --- | --- |
| Nadia, since 2021 | the web pages (React) | yes: `home-example/nadia/` |
| Tomas, since 2023 | the web pages (React) | no |
| Ines, since 2022 | the API (Python) | yes: `home-example/ines/` |
| Kofi, since 2024 | the API (Python) | no |
| Mila, since 2022 | the database | no |
| **Sam, since today** | a bit of everything | no |

`STANDARDS` says what the team decided, with the files each standard holds for. It doesn't say where the standard is written:

| Files | Standards |
| --- | --- |
| every file | 3: tests, errors, commits |
| `src/` | 1: what an error says |
| `src/`, every `.tsx` file | 3: functions with hooks, props, how to call the API |
| `*.test.ts`, `*.test.tsx` | 3: mocks, what to test, how to find an element |
| `src/api/`, Python | 5: async, arguments, `ErrorReply`, error paths, no query in a handler |
| `src/database/` | 3: queries in a repository class, transactions, the way back of a migration |
| `infra/`, Terraform | 3: variables, their descriptions, `prevent_destroy` |

One of them, the one on queries, holds for the API and for the database. A test of a web page is a `.tsx` file too, so
it has 10 standards. A handler has 9, a file of the database 7, a Terraform file 6.

| Ticket | What it is about | Where |
| --- | --- | --- |
| QB-251 | The checkout crashes without a delivery day | One function, and the error names it |
| QB-252 | Make each check of the payment testable alone | Six files that share one state |
| QB-253 | Move from moment to date-fns | Six files, three kinds of use |
| QB-254 | Write the missing tests for the old sign-in | Eight files that nobody knows any more |

A ticket says what somebody knows: where to look, which ways there are, what went wrong before. It doesn't say how to start. That is worked
out in `planning/`.

| Bug in `src/api/refunds/check.py` | What somebody saw | Fields in its rule |
| --- | --- | --- |
| QB-261 | It crashes for a company, because `customer_id` is null | `customer_id`, `company_id` |
| QB-262 | A payment with a time in its date is refused | `paid_on` |
| QB-263 | A refund with tax in it is refused. A company pays no tax | `net`, `tax_rate`, `amount`, `company_id` |

The pull request that `ci/` reviews is ticket QB-271: `POST /api/webhooks/payment`, for a payment that never answered. Its code is in
`demo/payment_pull_request.py`, because nobody has merged it.

`known_about(question)` stands for Kofi: how the number of copies changes, and how old it may be. He says it only when somebody asks.
`refine/` works with the bugs and with him.

**Remember:** the list of what was agreed is the measure. A session has a standard only when that line is in its context.
