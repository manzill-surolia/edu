# workflow · Task 1.4: steps that open one after the other, and a hand-over a person can use

| File | Exam page | What it does |
| --- | --- | --- |
| `email_desk.py` | D1.4 | The program. `EmailDesk.handle()` takes one email to a payment, an answer or a person |
| `gate.py` | D1.4 | `Gate` stands around the tools: `why_closed()` is the whole workflow, `record()` learns from the results |
| `concerns.py` | D1.4 | `split()` lists the concerns, `EmailCase` is the shared record, `combine()` makes one plan and checks the limit |
| `handover.py` | D1.4 | The fields of a hand-over note, who fills them, and when a note is refused |
| `old_desk.py` | D1.4 | The desk as it was: three versions with one mistake each |

Customers write to this desk about claims that were already paid. It may pay up to $500 for one email without a person.

```
email --> split: a list of concerns
   |
   v
verify_customer --------- false --> hand_to_person
   | true
   v
read_damage, read_payments, read_account   (one reply, one record)
   |  every concern looked into
   v
combine_findings: one plan, each piece of work once
   |
   |-- total up to $500 ----> pay_claim, exactly the total, once
   |-- above, or no tool fits --> hand_to_person: the note with all its fields
   |-- nothing to pay ------> only the answer to the customer
```

An email that is neither paid nor handed over when the run ends goes to a person too, unless there was nothing to pay and
the customer has an answer. A payment without an answer to the customer goes on a person's list, `REVIEWS` in `backend/store.py`.

A call that comes too early doesn't run. Claude gets the reason as the call's result, marked `is_error`, for example
"The sender is not verified. Call verify_customer first, with the policy number in the email."

| The old desk's mistake | What it does | What the desk does now |
| --- | --- | --- |
| "ALWAYS verify the sender" stands only in the prompt | An address that is not on file gets $250 | The same prompt, tools and request, with the gate around the tools |
| Three concerns in one pass, each paid when it is read | The drying is paid twice, the premium is never looked at | A list, one record, and one plan before any payment |
| The hand-over is one free text | A person gets 9 words after 8 calls of work, and starts again | Six fields from the records, three from Claude, and a gap is refused |

Why the two concerns belong together: $250 of the invoice was not paid, so the shop never dried the wall, and the plaster
came off. The new quote has the drying in it again. Each look-up is right on its own ($250 and $620). Only side by side do
they show that $620 covers both.

## Prompt, forced call or gate

| Where the rule stands | What it can promise |
| --- | --- |
| The system prompt, or examples in it | The right order in most runs. Good for tone and judgement, too little for money |
| `tool_choice` that forces `verify_customer` in the first turn | That the check is called. Not that it said true, and nothing about the calls after it. Claude Opus 5.6, the model used here, and other new models refuse a forced call with a 400 error ([models](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools#forcing-tool-use)) |
| The check inside the payment tool | No payment without a check. But the answer is only "not paid", so nobody learns what is missing |
| A gate in front of `pay_claim` | No payment before `verified_status` is true, and the reason goes to Claude and to the person |

In the Claude Agent SDK such a gate is a `PreToolUse` hook that returns `permissionDecision: "deny"` with a
`permissionDecisionReason`, and a `PostToolUse` hook does what `record()` does here.

## Who fills the hand-over note

| From the desk's records | From Claude |
| --- | --- |
| customer, claim, paid so far, why a person, earlier emails; the findings as they stand in the plan | root cause, recommended range, rationale |

Claude wrote the findings too, one sentence for each concern, when it made the plan. A plan with a blank finding is refused:
the gap would only show in the note. The amounts in the plan come from the look-ups. The conversation itself is not in the note: it belongs in an archive, not in front of the person who decides.

The old versions run with scripted replies only. The scripted Claude makes two mistakes on purpose, so that the code has
something to stop; how often a real model makes them is not measured here. A `--live` run answers the three emails with
real Claude, about 20 calls. The desk takes the sender's address as proof of who is writing. An address can be faked, so a
real insurer would take it from a sign-in or send a code to it.

**Remember:** a prompt asks for the right order, a gate makes sure of it. And a person can only decide from what the note says.
