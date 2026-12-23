# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `claims_desk.py` | `loop/agent_loop.py`, `loop/old_loops.py` and the tests |
| `risk_queue.py` | `coordinator/risk_desk.py`, `coordinator/old_desk.py` and the tests |
| `approval_request.py` | `subagents/approval_note.py`, `subagents/old_team.py` and the tests |
| `customer_emails.py` | `workflow/email_desk.py`, `workflow/old_desk.py` and the tests |
| `payout_queue.py` | `hooks/payout_desk.py`, `hooks/old_hooks.py` and the tests |
| `audit_jobs.py` | `decomposition/audit_desk.py`, `decomposition/old_desk.py` and the tests |
| `claim_days.py` | `sessions/long_claim.py`, `sessions/old_desk.py`, `sessions/sdk_sessions.py` and the tests |

`claims_desk.py` is a function that gets each request and returns a reply in the shape of the SDK's response objects. It
decides from the tool results in that request and from nothing else, by the rules in the tools' descriptions. That is why
a loop that leaves the results out gets the same question again.

`risk_queue.py` holds the queue of four claims and one function that plays four roles, the coordinator and its three
subagents. The system prompt of a request tells it which one it is. Its `synthesis` uses every incident in its prompt, also
one that belongs to another claim.

`approval_request.py` plays five roles, a coordinator and four subagents. The coordinator does what its prompt and the
`Agent` tool's text tell it: without a word about it, it passes nothing on and starts one subagent at a time. The writer
can only use findings that stand in its prompt.

`customer_emails.py` holds three emails: three concerns in one, a stranger who writes in a customer's name, and a small
missing amount. Its scripted Claude makes two mistakes on purpose: it asks for the payment before it has checked the sender,
and it lists the same work under two concerns. What happens then depends on the code around it.

`payout_queue.py` compares three dates by the rules in the prompt. It makes its mistakes on purpose: it reads `12/04/2026` as
12 April, it takes a number of seconds as "some time ago", it asks for any amount, and one of its reasons is too short. With
the hooks in place it gets no date in those forms, and no payout over the cap goes out.

`audit_jobs.py` reads the first three documents of a request closely and skims the rest, so it depends on the code how much
it notices. For the open question it starts with the obvious guess and goes by the numbers in the results: a look-up that
explains little leads it to the next one, and one that explains enough ends the search.

`claim_days.py` knows what stands in its conversation: the documents it has read, or the summary it was given. It reads a document
again only when a message names it, because nothing else could tell it that there is a new version. On purpose it takes over the
days of a settlement that was worked out before in the same conversation.

With `--live`, `claude_env.get_client()` ignores these functions and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
