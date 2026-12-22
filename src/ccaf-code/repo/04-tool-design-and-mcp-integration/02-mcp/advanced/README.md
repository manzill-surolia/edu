# advanced/ · sampling, notifications, roots

`sampling_notifications_roots.py` (4.9) runs a scripted exchange between a fake host and a server tool,
printing every JSON-RPC message:

1. The server asks for **roots** (`roots/list`) and only reads files inside them.
2. It sends **progress notifications** while it works (no id, no reply).
3. It asks the host's model for a summary through **sampling** (`sampling/createMessage`); the host decides
   whether to allow it and which model answers.

`--sdk` runs the same tool on the real SDK (2.x): the tool asks for roots and a completion through
parameters marked `Resolve(ListRoots())` and `Resolve(Sample(...))`, reports progress with
`ctx.report_progress()`, and an in-process `Client` answers with `list_roots_callback` and
`sampling_callback` (a local stub, so no API key is needed). The 2026-07-28 spec marks sampling and roots
deprecated (SEP-2577); they still work, and the exam syllabus still covers them.

Not shown in code: **elicitation** (`elicitation/create`), where a server asks the user for structured input
mid-call, for example to confirm an amount before a refund.
