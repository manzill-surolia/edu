# refine · The conversation with Claude

| File | Exam page | What it does |
| --- | --- | --- |
| `loop.py` | C2.4 | The program: the run without examples, the run with them, then both functions on the club's forms |
| `messages.py` | C2.4 | Every message: the sentence, the examples, "please fix it", and the failing case |

| | Without examples | With examples |
| --- | --- | --- |
| First message | The sentence | The same sentence, and three pairs of input and output |
| What we look at | Dates, spaces and addresses, one by one | Every case, exactly |
| Next message | "The spaces are not right yet. Please fix it." | Input, expected, actual, and where they differ |
| The end | After two versions, as in the case study | When every case passes, or after 4 versions |

Each run is a conversation of its own, and a conversation only grows: no earlier message is changed. A reply that was
cut off or refused holds no version, so the program stops and says so.

**Remember:** if you know what should come out, show it. "Please fix it" leaves Claude with the same guess as before.
