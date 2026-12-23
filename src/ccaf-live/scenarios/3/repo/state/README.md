# state · What is done, in files

| File | Exam page | What it does |
| --- | --- | --- |
| `manifest.py` | S3.6 | Keeps the list of tasks, and saves each task's findings before it is marked done |

A live run writes the folder `research-run/`:

| File | What is in it |
| --- | --- |
| `manifest.json` | Every task with its state: T1 `done`, T2 `open`, T3 `failed (timeout)`. Also the searches that got no answer |
| `T1.json` | The findings of task T1, each with its source |
| `report.md` | The finished report |

After a crash the next run reads `manifest.json`, skips T1 and goes on with T2.

**Remember:** a conversation can be lost or grow too long. A manifest is small, exact, and any new process can read it.
