# demo · Sample input, so the programs stay free of it

| File | Used by |
| --- | --- |
| `first_day.py` | `memory/who_gets_what.py` and the tests: who starts Claude Code, and the five files that Claude opens |
| `moving_day.py` | `rules/move_to_rules.py` and the tests: the files Claude opens, four that somebody will write next month, and the patterns that Tomas tries first |
| `kofis_day.py` | `commands/run_a_command.py` and the tests: four lines that Kofi types, and a scripted Claude that scans `src/api` and changes the imports |
| `monday.py` | `planning/start_a_ticket.py` and the tests: what Tomas says about four tickets, and a scripted Claude that works on them |
| `checkout_code.py` | `monday.py`: the TypeScript that the scripted Claude writes |
| `four_requests.py` | `refine/next_message.py` and the tests: what Ines and Kofi type for four jobs, and a scripted Claude that answers |
| `api_code.py` | `four_requests.py` and the tests: the Python that this scripted Claude writes, one version per message |
| `payment_pull_request.py` | `ci/pipeline.py` and the tests: pull request QB-271, a webhook with its tests, after each of two pushes |
| `payment_review.py` | `ci/pipeline.py` and the tests: a scripted Claude that reviews this pull request and writes more tests for it |

Sam has no home folder in `home-example/`, because his laptop is new. That makes him the useful test: whatever his Claude knows
comes from the repository.

The scripted Claude in `kofis_day.py` takes its facts from the tool results it is sent. It also does one thing that nobody asked for: it
deletes a file. That is there on purpose. It says nothing about how often a real Claude does it, only what the set-up lets happen. The
one in `monday.py` tries to edit in plan mode, and its first plan forgets a file, for the same reason. The one in `four_requests.py` misreads
descriptions, and its first `slug()` misses two of the tests that it was given. The one in `payment_review.py` writes a test that holds on
to a bug, and finds nothing wrong with it in the session in which it wrote it.

**Remember:** check a set-up as the newest developer. Everybody else may have something that hides the gap.
