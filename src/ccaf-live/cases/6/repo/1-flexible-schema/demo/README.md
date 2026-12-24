# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_claims.py` | `extraction/extract.py` and the tests |

It holds two lists of eight replies, one reply per claim, in the shape of the SDK's response objects.

| List | What the scripted Claude does |
| --- | --- |
| `RIGID` | Copies five dates as printed in another format, and puts a date in two forms that don't settle one |
| `FLEXIBLE` | Follows the prompt for seven claims. For `CLM-3002` it guesses, so the run shows code catching a guess |

With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how often Claude guesses.
