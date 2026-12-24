<!--
The worked examples for questions: which tool first, and why not the others.
  - What it is for: the three tool descriptions are clear, but
    "Is it paid?" can still fit two of them.
  - Who reads it: examples/prompt.py takes out these notes and puts
    the rest behind the instruction. Nothing else loads it.
  - After a change, run python -m examples.example_desk: it compares
    the choices with backend/questions.py.
  - Parts of an example: shows, then <question>, <why> and <answer>,
    the name of the tool.
  - No example may come from backend/questions.py.
-->
In the examples the answer is the name of the tool to call first. Call that tool, don't write its name.

<examples>
<!-- Step 7: Say why the tool fits, and why the likely other one doesn't.
     Why: the question sounds like a check, so the wrong choice is easy.
     - Forcing a tool call wouldn't help: a tool is already called,
       only not the right one.
-->
<example shows="it sounds like a check, but one source knows">
<question>Did we pay Kettle & Cup's KC-88 in March?</question>
<why>The ledger alone knows what was paid. compare_sources is for two sources that already disagree, and nobody says so here. A
mail only shows what somebody wrote about it.</why>
<answer>read_ledger</answer>
</example>

<example shows="two sources that disagree">
<question>Kettle & Cup wrote that KC-88 is $96.50, our record says $69.50. Which one is it?</question>
<why>Two sources are named, and they differ. read_ledger would only bring back one of the two amounts again.</why>
<answer>compare_sources</answer>
</example>

<example shows="a promise, not a booking">
<question>Will Brown Bakery take the wrong flour of B-207 back?</question>
<why>A promise is in a mail. The ledger has totals and dates, so its answer would look complete and leave out the promise.</why>
<answer>search_mail</answer>
</example>
</examples>
