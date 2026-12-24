# prompts · What Claude is told

| File | Exam page | What it does |
| --- | --- | --- |
| `flexible.md` | C6.1 | The prompt after the change: eight date rules, each with a reason |
| `rigid.md` | | The prompt before the change: "mark it null", while the schema refuses null |
| `load.py` | | Reads a prompt and cuts off the comments, which are for people |

| The schema says | The prompt says |
| --- | --- |
| Which fields there are, and that null is allowed | How to turn each format into ISO |
| `unclear` is a possible value | When a date is unclear, and when it is not |

The example dates in the table are not in any form in `documents/`. A test form used as an example would hand Claude its
own answer. Nor does "not ISO" mean `unclear`: a date that can be read is converted.

**Remember:** the schema makes room for an honest answer. The prompt says when to use it.
