# review · Task 5.5: which values a person checks

| File | Exam page | What it does |
| --- | --- | --- |
| `review_day.py` | D5.5 | The program. `FormDesk` learns from labelled forms, then decides day after day what goes on by itself |
| `read_form.py` | D5.5 | One form in, four values out, each with a confidence. What can't be used counts as "not read" |
| `calibration.py` | D5.5 | `Labels`: how often Claude was right, for each field on each kind of form, and the thresholds that follow from it |
| `worklist.py` | D5.5 | The list for the people who check: as long as their day, with the reason for every value |
| `old_rule.py` | D5.5 | The rule as it was: one average and one threshold for everything |

The forms are in `backend/loan_forms.py`.

```
last month's forms, 50 of each kind, read by people
      |
      v
Labels: right or wrong, for each field on each kind of form <---+
      |                                                         |
      v  thresholds                                             |
today's forms --> Claude: each field with its own confidence    |
      |                                                         |
      +-- at or above its threshold --> a sample, 4 of each kind, checked first
      |                                       |
      |                                       v
      |                                 goes on by itself
      |
      +-- below it, or no threshold --> today's list, 50 forms at most
                                              |             |
                                              v             v
                                       a person checks   no room: waits for tomorrow
```

## The same forms, two rules

| | One threshold, 0.90 | A threshold for each field and kind |
| --- | --- | --- |
| Forms with a value for a person | 189 of 500. In 159 of them it is only the name, and labelled names were all right | 35, and 43 on the list with the sample |
| What people can't check | 139 forms go on unchecked | Nothing. A form without room would wait |
| Wrong values that go on | 23, and Claude was sure of each one | 2 |

The queue doesn't get shorter because people look away. It gets shorter because names no longer fill it. That makes room for the income
on handwritten forms, which the 0.90 lets pass.

## Why Claude can be sure and wrong

The confidence is about the text that Claude gets. The scanner reads "$5,200" on the paper as "6,200", and nothing in the text shows
it. No prompt and no threshold can find that. So the income on handwritten forms has no threshold, and a person checks each one.

The amount goes wrong in the same way, but it stands on the form twice, in digits and in words. When the two don't agree, Claude is less
sure (0.53 in the example), and a threshold works. This shows how to repair the income: a paper form that asks for it in words as
well would do more than any threshold. What people correct tells you where to look.

## The numbers in the code

| Number | Why |
| --- | --- |
| Goal 98% | A decision of the bank. The library page takes 95% |
| 20 labels above a threshold, all of them near it | With fewer it can be luck. Even 20 right ones out of 20 only show that at least 86% are right (with 95% certainty) |
| The newest 50 labels | So old forms can't outvote new ones |
| A sample of 4 forms of each kind a day | An error in one of ten values is found within five days in 88 of 100 cases |
| 2 wrong values in one sample | If 98% were right, this would happen once in about 430 samples. One wrong value can be chance |

In this run the bank has a new paper form: the date stands on a line and no longer in boxes, so the scanner misreads it too. The
labels of last month can't know that. The made-up forms are arranged so that the sample finds it on the first day. With real forms it
can take some days, and until then such values go on.

## In code, and only in the prompt

| In code | Only in the system prompt |
| --- | --- |
| The thresholds, and what goes to a person | That a higher confidence means a clearer text |
| A confidence outside 0 to 1, a value in a wrong form or no answer counts as "not read" | That Claude returns null and doesn't guess |
| A new kind of form goes to a person until there are 20 labels | |
| Nothing goes on before the sample is checked | |

What people find in the queue is no label. The queue holds only the doubtful values of a field, so it would make the field look
worse than it is. Labels come from the sample, and from a field of which people check every value. The labels of the sample are all
from above the threshold. To see whether a threshold could be lower, let people read a new set of forms from time to time.

The scripted Claude gives a confidence that follows from the form's text. How sure a real model is, and what that is worth, is
not measured here. A `--live` run reads 75 labelled forms and 24 of today's, with one call for each (99 calls). It works out its own thresholds.
The person is played by `on_paper()`, and it never makes a mistake. Real people do.

## Where this differs from the library page

- The page writes its thresholds into a configuration file and into `.claude/rules/`. Rules guide Claude Code when it edits the code. They route no
  form. Here code works the thresholds out from the labels, because they belong to one prompt and one model.
- The page compares the accuracy of a segment with its confidence threshold. These are two different numbers. Here `GOAL` is for the
  accuracy, and a threshold is for the confidence.
- When no threshold reaches the goal, the page takes the highest one. Here a person checks the field.
- The page's risk is the distance to the threshold times the share of wrong values. A field without a threshold has no such distance. Here the risk is
  how often such values were wrong so far.
- The page lets Claude name the kind of document. Here the bank knows from which way the form came in, so a wrong guess can't pick a
  softer threshold.
- The page forces a tool call with `tool_choice`. That is the exam's answer. Newer models, among them the default here, Claude Opus 5.6, answer it with an error 400.
  Here structured outputs give the same fixed fields. Their schema can't limit a number to 0 to 1, so code checks it.
- The page picks its sample with `random.sample`. Here `evenly()` does it, so that every run is the same. A `--live` run uses `random.sample`.
- 500 forms for which nobody waits are a case for the [Message Batches API](https://platform.claude.com/docs/en/build-with-claude/batch-processing), at half the price.
  This program sends one request after the other, to stay short.

**Remember:** a confidence says how sure Claude is, not how often it is right. Measure that for each field and each kind of form.
