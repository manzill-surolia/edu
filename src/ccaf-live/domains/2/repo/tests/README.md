# tests · One file per task, and one for the loop

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_agent.py` | | All results of one reply go back in one message; a cut-off reply runs no tool; an end without words is no answer; a `tool_choice` goes with the first request only |
| `test_descriptions.py` | D2.1 | Every example works and returns the fields that the text promises; a missing part or an old name is found, and so is a word in the prompt that pulls to a tool; wrong input is refused before anything is read; old and new texts send the same questions to different tools |
| `test_errors.py` | D2.2 | Every failure has the right category; only a transient one is repeated, and the money goes out once; the weekly limit holds for parts and several claims; each category reaches its own team, with a ticket even when Claude opens none |
| `test_roles.py` | D2.3 | Each agent is sent the tools of its job, and a call outside the list opens nothing; the first call is asked for again when it is missing; nothing is looked up before the event is recorded; no report is filed with a figure that wasn't found in the source of its line |
| `test_servers.py` | D2.4 | Everyone gets the team's servers, and nobody else gets Priya's; a secret in `env`, `headers`, `args` or `url` is found, and the project's files have none; every variable is explained; a server that fails leaves the others working; the catalog says what the tool says, and one read replaces a look-up per claim |
| `test_builtin.py` | D2.5 | Grep looks inside files, Glob only at names; Edit changes nothing when its text is there twice; Write replaces no file that nobody has read; no path leads out of the project; one search misses who uses a function under another name, and the portal's tests notice it |

```bash
python -m unittest
```

**Remember:** the picks in these tests are scripted, so the tests hold the code, not Claude.
