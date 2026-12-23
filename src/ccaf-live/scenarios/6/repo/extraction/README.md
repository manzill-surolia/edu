# extraction · From text to a record

| File | Exam page | What it does |
| --- | --- | --- |
| `extract.py` | S6.1 | The request every program here sends to Claude, and the check that a tool was called |
| `missing_values.py` | S6.2 | Shows what a closed schema refuses, and what to do with each kind of gap |
| `few_shot.py` | S6.3 | Builds the prompt with examples, which S6.4 to S6.6 send, and compares it with the plain one |
| `examples.py` | S6.3 | The examples: one per format, with the reason behind the answer |

| `tool_choice` | What Claude may do | Use it when (exam answer) |
| --- | --- | --- |
| `auto` | Answer in text, or call a tool | Text is a fine answer too |
| `any` | Must call one of the tools | You need a record, but the document type is unknown |
| `{"type": "tool", ...}` | Must call that tool | You know exactly which one has to run |

Most current models answer the last two with a 400 error. This project sends `auto` with strict tools and checks for the call.

**Remember:** the record is the tool's input. No tool call, no record.
