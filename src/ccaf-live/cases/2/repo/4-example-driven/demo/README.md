# demo · Scripted Claude, so the project runs without a key

| File or folder | Used by |
| --- | --- |
| `signup_session.py` | `refine/loop.py` and the tests: the replies of both runs, in order |
| `versions/` | The four versions of the function, as files you can open and run |

| Version | Written after | What is wrong with it |
| --- | --- | --- |
| `versions/sentence_1.py` | the sentence | Spaces stay. A bad address stops the function with an error |
| `versions/sentence_2.py` | "The spaces are not right yet. Please fix it." | Any text with an `@` is a good address now, and the answer has a new field |
| `versions/examples_1.py` | the sentence and three examples | Month 13 is accepted: it looks at the day only |
| `versions/examples_2.py` | the failing case | Nothing that the four cases or the club's forms show |

Run one yourself: `python -m checks.run_code demo/versions/examples_1.py`.

The four versions are written by hand, after the case study's story. The repaired one comes only when the message really
holds the failing case; for any other message the script sends the first version again. With `--live`,
`claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how many tries real Claude needs.
