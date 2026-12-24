# extraction · Task 4.3: a strict shape, with room for the true answer

| File | What it does |
| --- | --- |
| `record_desk.py` | The program. `read_post()` records today's documents, `file_document()` says where each record goes, `then_tool()` picks the tool after the head, `head_then_rest()` asks for the head and then the rest with that tool |
| `tools.py` | The two strict tools, field by field, `extract_metadata` for the head of a document, and `misfits()`, which holds a value against a schema |
| `request.py` | `tool_request()` builds one request, `read_call()` reads the reply, `record_of()` asks a second time if no call came, `choice_for()` and `metadata_of()` force `extract_metadata` first |
| `old_desk.py` | The desk before: JSON on request, then a tool that wants a text in every field |

```
document + two strict tools --> Claude
  no tool call -----------------> ask once more, then a person
  a tool call: its input is the record
    record_receipt -------------> the books, paid already
    record_supplier_paper
      credit_note, other -------> a person, with its name
      invoice, sums differ -----> a person sees both sums
      invoice, sums agree ------> the pay list
```

| What the document is like | A closed schema gets | This schema gets |
| --- | --- | --- |
| It has no order number | `PO-310`, made up from the invoice number | `null` |
| It is a kind that nobody listed | "invoice", so it is paid | "other" and "statement of account" |
| A deposit is paid already | $60.00, there is only one field for money | $60.00 and $20.00, so $40.00 to pay |
| Its total is not the sum of its lines | $421.00, and nobody notices | $421.00 and the lines, so code can compare |

The left answers come from the scripted replies in `demo/`. The words of the request are the same in both runs, "never guess"
included. A prompt can't help when the schema has no field for the truth.

| `tool_choice` | What Claude may do | Use it when |
| --- | --- | --- |
| `auto` | Call a tool, or answer in words | An answer in words is fine too |
| `any` | Must call one of the tools | There are several schemas, and the kind of document is unknown |
| `{"type": "tool", "name": ...}` | Must call that tool | You know which one has to run, or one step must come first |

**What to use now:** Claude Opus 5.6 and 5.5, Sonnet 5.6 and 5.5, Fable 5.2 and 5.1 and the Mythos models of the same numbers answer
`any` and a named tool with a 400 error. Others, such as Haiku 5.5 and Opus 5, accept both
([Forcing tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools#forcing-tool-use)). `auto` works on
all of them, together with three things: `strict: true` on the tools, a message that asks for the call, and code that checks for it.
If one step must come first, offer only that tool in the first request.

**One extraction before the rest (step 8):** `metadata_of()` sends `extract_metadata` alone to `claude-haiku-5-5` (or
`CLAUDE_FIRST_MODEL=` in `.env`) with `tool_choice: {"type": "tool", "name": "extract_metadata"}` and no `thinking` field: a forced
call skips thinking, and `"enabled"` would make it a 400 error. `choice_for()` gives `any` when several tools are offered, and
`auto` on the models that refuse both. The kind in the head then picks the one tool for the rest, or a person:
`head_then_rest()` sends a second request with only that tool, so the enrichment always comes after the head. The run
prints it as `CH-5521  receipt  -> record_receipt, total $37.45, asked twice`.

- **What strict promises:** when Claude stops with `tool_use`, the input fits the schema. After any other stop reason don't use a
  call. `schema_enforcement_failed` is rare and worth a second try.
- **What a strict schema can't hold:** `minimum` and `maximum`, `oneOf`, and OpenAPI's `nullable` give a 400 error. Write
  `["string", "null"]` for a value that can be missing. Check ranges in code
  ([Schema rules](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules)).
- **Required or not?** The library page leaves a value that can be missing out of `required`. The docs today advise to keep every
  field in `required` and to allow null, because Claude can skip an optional field even when the document has the value.
- **"other" is not "unclear".** "other" is a kind that Claude can name and the list can't. Add "unclear" as a further value when
  a document can leave the question open. It then goes to a person too.
- **Rules for the form go in the prompt too:** dates as YYYY-MM-DD, 1.250,00 as 1250.00. The schema can hold a date to its form.
  It can't know which date is meant: that is what the examples of Task 4.2 are for.
- **A tool or a JSON format?** `examples/request.py` uses `output_config` with a JSON schema: one fixed shape for every answer. Here
  Claude also has to choose between two shapes, and a tool per shape does that.
- **What stays open:** a statement that Claude calls an invoice fits the schema as well, and its sum agrees. Only a person who looks
  at samples can notice it. And LC-310 goes to a person at once: when it helps to show Claude the error and ask again is Task 4.4.

**Remember:** a schema decides what Claude can write, not if it is true. Leave a place for "not there" and for "something else".
