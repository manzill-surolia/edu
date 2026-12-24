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
<!-- Step 7: Create 2-4 targeted few-shot examples for ambiguous scenarios, saying why one tool was chosen over the others.

"Did we pay KC-88?" sounds like a check of two sources, so compare_sources is an easy wrong choice, although only the ledger knows what was paid. This is tool selection for ambiguous requests: forcing a tool call wouldn't help, because a tool is already called, only not the right one.

Good practice: for requests that could fit two tools, give 2-4 examples naming the right tool to call first and why the others are wrong.
Bad practice: only forcing a tool call, or adding "choose carefully": neither tells Claude which tool a borderline question needs.

So three examples each give a question, the tool to call first, and in <why> the reasoning for why one action was chosen over plausible alternatives: first_tool(client, question, system) asks with and without them.
-->
<example shows="it sounds like a check, but one source knows">
<!-- The <answer> is only the tool's name: the line above the examples tells Claude to call that tool, not to write its name. -->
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
