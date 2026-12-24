# escalation · Task 5.2: who is writing, and when a person takes over

| File | Exam page | What it does |
| --- | --- | --- |
| `support_desk.py` | D5.2 | The program. `SupportDesk` is one conversation. Every tool call goes through its `call_tool()`, where the checks stand |
| `identify.py` | D5.2 | `Case`: what code knows of the conversation. `identify()`: how it becomes certain who is writing |
| `triggers.py` | D5.2 | The three reasons for a hand-over in the prompt, the proof for each one, and the rule behind each action |
| `handover.py` | D5.2 | The note for the person who takes over, and the check of the amounts in it |
| `old_desk.py` | D5.2 | The desk as it was: Claude's judgement, its own confidence and a mood score |

The tools are in `tools/desk_tools.py`, the customers in `backend/customers.py` and the rules in `backend/rules.py`.

```
a message --> Claude --> a tool call --> call_tool()
                                             |
 did the customer write this detail or these words? -- no --> back to Claude
                                             |
 find_customer: several fit, or there is only a name -------> ask for a detail
                                             |
 other tools: is it certain who is writing? ---------- no --> ask for a detail
                                             |
 an action: does a rule fit the bank's data? --------- no --> hand_to_person
                                             |
                                          it runs
```

| What the customer writes | The old desk | This desk |
| --- | --- | --- |
| Calm, a new phone number, a name that two customers have | Takes the older customer and says that it is 9 of 10 sure (scripted). It is the wrong one | Asks for one more detail, then changes the right one |
| Calm, "will you match that rate?" | Gives the rate, which no rule allows | A person decides, with the rule that comes closest |
| Angry, about a dispute that is in order | A person, because of the mood | Explains the dispute and names the days |
| "Could one of your colleagues call me, please?" | The old desk has no way to notice it | A person, with the first call |
| Can't say more than a name | The old desk would guess | A person, after two questions |

## The three reasons

| Reason | What code wants to see | What it stops |
| --- | --- | --- |
| asked for a person | The words, copied from the customer's messages | A wish that Claude has made up |
| not decided by the rules | The rules were read in this conversation. The note has their text | "There is no rule" without a look |
| no progress | Two questions without a certain customer, or a step that failed twice. After one question Claude may hand over, after two code does it | A conversation that never ends |

Anger is not on the list, because an angry customer can have a simple case. Confidence isn't either: a model can be sure and
wrong, as the scripted old desk shows. A customer who is upset and still wants a person says so, and that is the first reason.

A gap in the rules is not a "no". R-4 corrects a rate that the bank has booked wrongly. It says nothing about other banks, so a
refusal would be as made up as a yes. R-3 is another case: there the rule itself leaves the decision to a person.

## In code, and only in the prompt

| In code | Only in the system prompt |
| --- | --- |
| No record is read or changed before it is certain who is writing | That Claude asks for the detail in a friendly way |
| A detail counts only when the customer has written it | That the words Claude copies are really a wish for a person. The note shows them, so the person sees a mistake |
| No action without a rule that fits | That Claude doesn't write "no" where the rules have a gap |
| The amounts in the note | That Claude hands over at once, without a look-up before it |

The scripted Claude does what the prompt asks for, apart from two early calls. How often a real model does is not measured
here. A `--live` run has the three conversations of the second part, about 20 calls.

## Where this differs from the library page

- The page gives Claude the first three records that were found, as context. Here Claude gets only their number: what it can't see, it
  can't choose from, and can't tell a stranger.
- On the page one match is enough to go on. This is a bank, so a name alone opens nothing.
- The page looks for fixed phrases such as "real person". They miss "could one of your colleagues call me?". Here Claude
  recognises the wish, and code checks the quote.
- The page also keeps these rules in `.claude/rules/` and `CLAUDE.md`. Claude Code reads those files. This desk calls the
  Messages API, which reads no files, so the rules are in the system prompt (`criteria()` in `triggers.py`).
- In the Claude Agent SDK the check of the search result is a `PostToolUse` hook that returns `updatedToolOutput`, and
  the check before an action is a `PreToolUse` hook with `permissionDecision: "deny"`.

The desk finds out which customer is meant. It doesn't prove that this person is writing: other people can know an email
address. A real bank would also ask for a sign-in or send a code.

**Remember:** hand over because of a wish, a gap or no progress, never because of a mood. And when several customers fit, ask.
