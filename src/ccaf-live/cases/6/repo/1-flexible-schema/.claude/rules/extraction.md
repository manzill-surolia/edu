---
# The team's standards for extraction: how a schema, a prompt and a
# check work together here.
#   - Loaded by: Claude Code, when Claude reads or edits a file that
#     matches paths below, such as schemas/claim_tool.py.
#   - So the standards are there when the extraction changes, and cost
#     no context in other work. Nobody calls it.
#   - Parts: the five standards, then how each kind of date is recorded.
#   - Claude Code removes the frontmatter, these comments included,
#     before the rule reaches Claude.
paths:
  - "schemas/**/*"
  - "prompts/**/*"
  - "extraction/**/*"
  - "validation/**/*"
---
# Extraction standards

1. Ask for a converted value twice: as the form prints it (`claimDateRaw`) and converted (`claimDateNormalized`).
2. A conversion comes with a confidence (`certain`, `probable`, `unclear`) and a note that gives the reason.
3. A field that a valid form may lack accepts null. Every key stays in `required`, so a gap is a visible null. Write
   null as a type (`["string", "null"]`), never as `nullable`: in a strict tool, the newest Claude models answer that
   word with a 400 error.
4. A new format needs a row with a reason in the table of `prompts/flexible.md`, and the same reading in
   `validation/dates.py`.
5. A value that nobody can settle is null and `unclear`. Never a likely value.

## Dates

- ISO, and a month-first date with one reading (`01/15/2024`): `certain`.
- One reading in another format (`15/01/2024`, `January 15, 2024`): `probable`.
- Two readings (`03/04/2024`) without the order printed beside the date: null, `unclear`.
- No claim date in the form: null for the date and the confidence. Another date on the form is no substitute.
