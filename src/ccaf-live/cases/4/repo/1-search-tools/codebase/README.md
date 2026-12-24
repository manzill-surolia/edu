# codebase · The code the tools search in

`teamcal/` is a small team calendar, written for this case study: 11 Python files and `settings.toml`. The search tools
only read it. Nothing in this project runs it.

| File in `teamcal/` | What it holds for the search |
| --- | --- |
| `user_service.py` | The definition of `UserService`, and `UserServiceError`, a longer name with the same letters |
| `sign_in.py`, `admin.py` | Five uses: imports, a call, a base class, a type hint |
| `invites.py` | Three uses, two of them as `People`, because of `import UserService as People` |
| `events.py` | `UserService` in a docstring, a comment and a log message; no use at all |
| `old_accounts.py` | `OldUserService`, another class, and a comment |
| `settings.toml` | A comment in a file that is not Python |
| `main.py`, `config.py`, `database.py`, `passwords.py` | The rest of the program, for the other questions |

| `UserService` stands in | Lines |
| --- | --- |
| Lines a text search finds | 17 |
| Real uses | 8: six with the name itself, two as `People` |

If you change a file here, change the places in `evals/questions.json` too. A test compares them.

**Remember:** real code is full of names in comments and messages. That is what makes a text search noisy.
