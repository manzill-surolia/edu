# demo · A pretend API, so the project runs without a key

| File | Used by |
| --- | --- |
| `pretend_api.py` | `recovery/run.py` and the tests |

It has the calls that the project uses, with the names and the result shapes of the SDK: `messages.count_tokens`,
`messages.batches.create`, `.retrieve` and `.results`, and `models.retrieve`.

| What goes wrong | How |
| --- | --- |
| An input over the window (12 files) | It really counts, 1 token for 4 characters, and refuses more than 4,000. Each time |
| An empty text block (3 deleted files) | It refuses the request. Each time |
| 5 errors of the server, one of them twice | The list `TROUBLE`, as in the case study's example |
| 1 chunk whose answer is cut off | The same list. The batch counts it as `succeeded` |

The results come in a mixed order, and the pretend Claude writes a short test for every function it sees. With `--live`
this API still plays the first batch, a small one of 10 pull requests, because real Claude has no reason to fail there.
The retry batch goes to the real API.

**Remember:** a pretend API proves what the recovery does with a failure. It says nothing about how often requests fail.
