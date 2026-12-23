# policies · What the support team decided

| File | Exam page | What it does |
| --- | --- | --- |
| `escalation.py` | S1.4 | Three triggers with examples for the prompt, and a counter for "stuck" |
| `refund_policy.md` | | The refund rules in words; `agent/prompts.py` puts them in the system prompt |

| Hand over | Keep the case |
| --- | --- |
| The customer asks for a person: at once | The customer is angry, but the problem is simple: offer the fix first |
| The policy is silent, or says a person decides | Two customers match: ask for the email |
| The same step failed twice | Claude "feels unsure" |

**Remember:** escalate on what can be checked, never on mood or on Claude's own confidence.
