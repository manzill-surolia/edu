# demo · A stand-in for Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `stand_in.py` | `refine/loop.py` without `--live`, and the tests |

It is a function that gets the same request as Claude and returns a test file. It looks at the standards in the request:

| Not in the standards | Then its tests |
| --- | --- |
| A function `create_...` | build their own data |
| The name of an existing test | write that test again |
| A word for the case, such as `Time zones` | leave the case out |
| An example, for refunds and reports | have the right name and values that prove nothing |

We wrote it that way to act out the case study's problem. With `--live`, `claude_env.get_client()` ignores it and returns
the real client.

**Remember:** scripted replies prove what the checks and the gate do. They say nothing about how well Claude writes tests.
