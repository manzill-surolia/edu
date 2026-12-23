# backend · The insurer's pretend systems

| File | What it does |
| --- | --- |
| `store.py` | 3 customers, 3 policies and 5 claims in memory. `READS` lists every document and page that a tool has opened, `REPORTS` what an agent has filed. `reset()` starts everything afresh, in the other files too |
| `documents.py` | Eight documents as plain text. `policy_terms()` takes the limits out of a policy's text, `search()` finds documents by their words, `amend()` changes a policy during a run |
| `public_web.py` | Two pages of other companies: an airline's flight status and the weather in Porto. `addresses()` finds the pages of one event |
| `issue_tracker.py` | The pretend GitHub: 41 open entries of the insurer's software project, as pages of 30 and through GitHub's own MCP server |
| `payouts.py` | Accounts, this week's payouts, tickets for a person, and a pretend bank that knows each transfer by its key |
| `outages.py` | What goes wrong next: a run or a test plans here that the bank or the claims archive doesn't answer |

| Claim | Policy | What happened | Amount | What the policy says |
| --- | --- | --- | --- | --- |
| TC-118 | LT-204 Ines Duarte | suitcase lost by the airline | $640 | covered; $565 after the deductible |
| TC-121 | LT-207 Marek Novak | laptop taken from a bag in a cafe | $1,180 | **not covered**: the bag was left unattended |
| TC-125 | LT-204 Ines Duarte | broken wrist after a fall | $920 | covered; $770 after the deductible |
| TC-127 | LT-211 Aisha Rahman | flight more than seven hours late | $90 | covered in full; no deductible for a delay |
| TC-129 | LT-211 Aisha Rahman | trip cancelled because of illness | $410 | **not covered**: before the policy started |

| Document | What it is |
| --- | --- |
| LT-204, LT-207, LT-211 | The policies. A policy's number is also its document number. LT-207 has no cover for a delay |
| DOC-31, DOC-32 | For TC-118: the claim form, and the airline's letter |
| DOC-33 | For TC-125: the report of the clinic in Porto |
| DOC-34, DOC-35 | For TC-127: the claim form, and the airport's notice of a strike |

| Account | Customer | State |
| --- | --- | --- |
| C-41 | Ines Duarte | active |
| C-42 | Marek Novak | **locked**: nothing may be shown or paid before the security team has checked it |
| C-43 | Aisha Rahman | active |

What a policy pays is written in its text and nowhere else. So every figure can be shown word for word in the document.
`about` in `documents.py` is a stored summary: in a real system a model would write it.

**Remember:** the backend never guesses. An unknown number raises an error; a search that finds nothing returns an empty list.
