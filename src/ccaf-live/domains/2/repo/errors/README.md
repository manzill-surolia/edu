# errors · Task 2.2: errors that say what to do next

| File | Exam page | What it does |
| --- | --- | --- |
| `payout_desk.py` | D2.2 | The program: four customers' messages with the old error, then with errors that have fields |
| `failures.py` | D2.2 | `Failure`: the one form of every error, and the categories |
| `payout_tools.py` | D2.2 | The three tools, and the code that names each failure where it happens |
| `recovery.py` | D2.2 | `Recovery`: repeats a call, or picks the team that takes over. `MOVES` says what each category means |
| `old_payout.py` | D2.2 | The desk as it was: the same tools, and "Operation failed" for everything |

Customers who are signed in ask this desk for the money of a claim. It may pay each customer up to $500 a week.

```
Claude: send_payout(TC-118, 565)
   |
   v
payout_tools.py: input -> account -> rules -> bank
   |                the first one that fails gives the category
   v
recovery.py reads errorCategory and isRetryable
   |-- isRetryable: true ----> the same call again, after 1 s and 2 s; then "no more"
   |-- anything else, or the third failure --> Claude, with the fields
                                  |-- validation --> corrects the input, or asks the customer
                                  |-- business ----> explains the rule, offers what is still possible
                                  |-- permission, transient --> escalate_request --> code picks the team
```

| What happened | errorCategory | isRetryable | What happens next | Who takes over |
| --- | --- | --- | --- | --- |
| No answer from the bank, first or second try | transient | true | Code makes the same call again | nobody |
| No answer, third try | transient | false | A ticket with what was tried | payments team |
| Claim number `127`, the day `1 December`, a claim that isn't this customer's | validation | false | Claude corrects it, or asks | nobody |
| $565 with a limit of $500 a week; a loss the policy doesn't cover | business | false | Claude explains and offers | claims manager, only when the customer wants it |
| The account is locked | permission | false | A ticket at once, no other offer | security team |
| A fault in our own code | unknown | false | A ticket at once | payments team |
| No claims since 1 December | no error: `claims` is `[]` | | Claude says so | nobody |

## The fields

| Field | For whom |
| --- | --- |
| `errorCategory`, `isRetryable` | Code and Claude. They decide what happens next |
| `user_message` | The customer: no codes, no names of systems |
| `system_message`, `attempted_action` | Claude, and the person who gets the ticket |
| `partial_results` | What is known in spite of the error: $500 can go out now |
| `suggested_alternatives` | What can be done instead |

`isError` is not one of them. It is a field of the MCP tool result itself, next to `content`. It is also the only thing that
[MCP](https://modelcontextprotocol.io/specification/latest/server/tools) says about a tool that failed: the names in the table are an
agreement between these tools and this agent. The Claude API calls the flag `is_error`; `agent/loop.py` passes it on.

MCP has a second kind of error, for a request that is broken itself, such as a tool name that doesn't exist. That one is a
protocol error and is meant for the program that asked. What Claude should read and act on belongs in a result with `isError: true`.

The library page has one more category, `authentication`, for a wrong key or login. A new category is a line in `Category` and
one in `MOVES`; a test fails when one of them is missing.

## Three places for a second try

| Where | Good for |
| --- | --- |
| Inside the tool | One slow request. The agent never learns that something was wrong, so keep it short |
| In front of the tool, as `recovery.py` does | All tools at once. Code can wait and count, and it stops after three tries |
| Claude calls the tool again | An agent without such code. Claude can read `isRetryable`, but it can't wait, and a [limit](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls) still belongs in the code |

A second try of a payment needs a key. After "no answer" the money may be out. The bank knows each transfer by its key, so the
same key gets the first booking back and nothing is booked twice. Until the bank confirms, the amount counts for the weekly
limit, and no other amount goes out for that claim.

## What is a rule in code, and what is only asked for

| In code | Only in the system prompt |
| --- | --- |
| Which errors are repeated, and how often | That Claude explains a rule before a person gets it |
| Which team gets the ticket | That Claude passes on `user_message` and keeps `system_message` to itself |
| That a locked account or a silent bank gets a ticket, even when Claude opens none | That Claude promises nothing |

The scripted Claude reads the fields and does what the prompt asks for. How often a real model does that is not measured here.
With `--live`, real Claude works on the same messages, about 35 calls. The bank and its trouble stay pretend.

**Remember:** an error is a message to whoever acts next. It says what kind of failure it was, and what can be done now.
