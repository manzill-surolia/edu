# codebase · The code the agent explores

`boxoffice/` is the web app of a small theatre, written for this case study: 15 Python files, `schema.sql` and a short
README. The tools only read it. This project never runs it.

| Folder in `boxoffice/` | What is in it |
| --- | --- |
| `web/` | The pages, with the login page and a small web server |
| `accounts/` | Members, passwords and sessions |
| `storage/` | The one place that opens the database, and its tables |
| `reports/` | Sold seats, for the staff |

| What it has for the agent | Where |
| --- | --- |
| The path `/login` in five lines, and only one is the right endpoint | `main.py`, `web/bookings.py` |
| Three helpers behind one function, so three files can be read at once | `accounts/sign_in.py` |
| A file that is too long to be sent whole, with the wanted function in the part that is cut | `accounts/users.py` |
| 25 database calls, more than one search result shows | `accounts/`, `reports/`, `web/` |

If you change something here, check `evals/login_flow.json` and run the tests.

**Remember:** in an unknown codebase nobody knows the number of steps in advance. That is why no fixed cap fits.
