<!--
C2.4 · The project's memory for Claude Code: cases first, and the cases decide
What it is for: Claude Code reads this file at the start of every session in this folder, so it checks its own work with
the cases and doesn't change them to get a pass. It is guidance. The rule that stops an edit of the cases is the deny
rule in .claude/settings.json. Parts: the function's job, how to work on it, how to run and test.
-->
# Sign-up forms: transform_user_data

A swim club's sign-up forms go through one function, `transform_user_data(data)`. This project asks Claude for it with
examples, runs every version against the cases, and sends the failing case back.

## Working on the function

- `examples/cases.json` says what comes out for each kind of input. Read it before you write code. Follow the rule
  behind the cases; never write code for one input.
- After every change run `python -m checks.run_code <file>`. You are done when it says that all cases pass. Show its output.
- Don't change `examples/cases.json`. If a case looks wrong, or one is missing, say so and show the input and the
  result you would expect. A person decides that.
- A case that fails after your change and passed before comes first.

## The rest of the project

- `checks/run_code.py` compares values and types exactly. Don't make it softer so that a version passes.
- New cases go at the end of the file: `checks/requirements.py` uses the first two.
- A wrong result on a real form becomes a case, and then the function is repaired.
- Test with `python -m unittest`, run with `python -m refine.loop` (scripted replies). Never read or print `.env`.
