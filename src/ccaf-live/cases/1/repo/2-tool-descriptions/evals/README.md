# evals · Two checks of the tool descriptions

| File | Exam page | What it does |
| --- | --- | --- |
| `compare.py` | C1.2 | The program: sends every labelled request with the vague words, the clear words, and the clear words plus the prompt |
| `audit.py` | C1.2 | Reads the descriptions only: what does each one lack, and are two too alike? |
| `requests.json` | | Five customer requests. `tool` is the one that fits; `null` means call nothing and ask |

| | `audit.py` | `compare.py` |
| --- | --- | --- |
| Needs Claude | No | Yes (scripted without `--live`) |
| When | On every change, in CI too: exit code 1 if it finds something | After a change to the words, before you ship it |
| Finds | A missing part, two texts that say the same | A wrong pick, and what it brought back |
| Can't find | A text that is false or unclear | Why Claude picked it |

The labelled requests are not in the prompt or the descriptions. If they were, the comparison would only test copying.

**Remember:** test both kinds of request. A description that takes every message has only moved the mistake.
