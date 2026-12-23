# mcp_server · The three tools

| File | Exam page | What it does |
| --- | --- | --- |
| `tools.py` | C1.1 | The tool definitions Claude reads (`TOOLS`) and the code that runs a call (`call_tool`) |

| Tool | Needs first | Returns |
| --- | --- | --- |
| `get_customer` | nothing | The matching customers and how they were matched (`email` or `name`). A match by name shows no email |
| `lookup_order` | a customer verified by email | The order: item, total, status |
| `process_refund` | a customer verified by email | The refund's reference |

The case study's Step 4 is here: each description names its prerequisite, so Claude usually starts with
`get_customer`. Usually is not always, which is why the hook exists.

A look-up by name must not show the emails it finds. Claude could pass one back to `get_customer`, and somebody who gave
only a name would count as verified.

**Remember:** a description tells Claude the order of work; only code can enforce it.
