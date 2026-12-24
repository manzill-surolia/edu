# validation · What code checks after Claude

| File | Exam page | What it does |
| --- | --- | --- |
| `dates.py` | C6.1 | Reads the printed date by fixed rules and keeps Claude's date only when both agree |
| `routing.py` | C6.1 | Looks for values that aren't in the form, then picks one of three routes |

```
claimDateRaw, for example "03/04/2024"
   |
   v
is it printed in the form? --no--> a person looks
   | yes
   v
how many dates can it mean?   (one order only, if MM/DD/YYYY or DD/MM/YYYY is printed beside it)
   |-- one, and Claude gave the same --> the date is kept
   |-- one, and Claude gave another  --> a person looks
   |-- two                           --> null and unclear, a person looks
   |-- none: unknown format          --> a person looks
```

| Route | When |
| --- | --- |
| `process` | The date is kept and was `certain`, and no field is open |
| `process with a note` | The date was converted (`probable`), or the amount or policy number is null |
| `human review` | No date is kept, or a value isn't printed in the form |

These routes say what happens to the record. Nobody approves a payment here.

What this check can't see: whether Claude copied the right date. If a form has no claim date and Claude takes the incident
date, that text is printed and has one reading. The prompt asks for the right one, and only a comparison with labelled
forms shows how often it goes wrong.

**Remember:** `certain` is Claude's own opinion. The form's text is the evidence.
