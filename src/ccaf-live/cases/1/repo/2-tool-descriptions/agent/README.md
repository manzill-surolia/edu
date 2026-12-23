# agent · The support agent

| File | Exam page | What it does |
| --- | --- | --- |
| `loop.py` | | Calls Claude, runs the tool it picked, sends the result back; keeps what was called and what came back |
| `prompts.py` | C1.2 | The system prompt: who the customer is, then the decision tree and three examples |

```
an order number?   --yes--> lookup_order, once for each number
   | no
several orders?    --yes--> lookup_customer_order_history
   | no
call no tool: ask for the order number, or offer the list
```

| Where a rule goes | Why |
| --- | --- |
| How the two tools differ: in the descriptions | They travel with the tools, so every program that uses them gets the rule |
| What to do when neither fits: in the prompt | A description speaks for its own tool, and this case belongs to neither |

**Remember:** descriptions first, then the prompt. Examples help most with the unclear cases, and each one gives its reason.
