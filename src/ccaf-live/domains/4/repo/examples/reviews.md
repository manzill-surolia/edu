<!--
The worked examples for reviews: who hears of an error?
  - What it is for: criteria/rules.md says "something fails, and
    nobody hears about it". The one who hears can be in another
    function. These show how to follow an error, and fine code.
  - Who reads it: examples/prompt.py takes out these notes and puts
    the rest behind the review rules. Nothing else loads it.
  - After a change, run python -m examples.example_desk: it counts
    the findings on PR-67 as criteria/score.py does.
  - Parts of an example: shows, then <change>, <why> and <answer>,
    a list of findings in the schema's form.
  - No example may come from a pull request in backend/.
-->
A function without a try is not a problem by itself. These examples show how to decide. Follow the error to the end, in code
that looks different too.

<examples>
<!-- Good practice: give the model pairs of examples, a real problem and a look-alike that is fine, each with its reason, so it learns where the line is. -->
<!-- Bad practice: showing only examples of problems: the model then reports every function without a try, even when its caller handles the error. -->
<!-- Step 6: -->
<example shows="nobody is left to hear of the error">
<!-- review_change(client, system) sends PR-67 with and without these examples, so the run can show which lines change from reported to left out. -->
<change>
paydesk/export.py
   5 + def save(rows):
   6 +     with open(EXPORT, "w") as out:
   7 +         out.write(as_csv(rows))
   8 +
   9 +
  10 + def nightly_export():
  11 +     """The clock starts this at 2 am."""
  12 +     save(ledger.today())
</change>
<why>The disk can be full, and save has no try. That alone is fine: the error goes on to the caller. But nightly_export has
none either, and only the clock calls it. The error ends here and no person hears of it. So report line 12, not save.</why>
<answer>{"findings": [{"file": "paydesk/export.py", "line": 12, "category": "error_handling", "problem": "An error of save reaches nobody", "goes_wrong": "The disk is full at 2 am, the export is missing, and no person is told", "level": "medium"}]}</answer>
</example>

<example shows="the caller tells a person">
<change>
paydesk/export.py
   5 + def save(rows):
   6 +     with open(EXPORT, "w") as out:
   7 +         out.write(as_csv(rows))
   8 +
   9 +
  10 + def export_button(window):
  11 +     try:
  12 +         save(ledger.today())
  13 +     except OSError as why:
  14 +         window.show(f"Not saved: {why}")
</change>
<why>The same save, still without a try. Its caller catches the error and tells the person who pressed the button. A second
try in save would only hide the error from that caller. Nothing to report.</why>
<answer>{"findings": []}</answer>
</example>

<example shows="a try that turns the error into an answer">
<change>
paydesk/limits.py
   8 + def daily_limit(shop):
   9 +     try:
  10 +         return settings.read(shop).limit
  11 +     except settings.Unreadable:
  12 +         return 0
</change>
<why>There is a try, but it tells nobody. 0 looks like a real limit, so the caller can't know that the settings were never
read. Look at what the except does, not at whether there is one.</why>
<answer>{"findings": [{"file": "paydesk/limits.py", "line": 12, "category": "error_handling", "problem": "Settings that can't be read look like a limit of 0", "goes_wrong": "Every payment of this shop is held back, and nobody knows why", "level": "medium"}]}</answer>
</example>
</examples>
