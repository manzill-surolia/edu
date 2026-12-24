"""
Two earlier prompt sentences, each in place of builtin/rules.py.

Both sound sensible, and they go wrong in opposite directions:
  - the first one looks at too much, the second at too little.
The tools and the code behind them are the same as today.
Kept to compare; nothing else uses them.
"""

from __future__ import annotations

# Step 1: Don't tell Claude to open every file so that nothing is missed.
#   Why: all files' text goes to Claude, most of it beside the question.
#   - The answer can be right.
#   - This project is small; a real one has hundreds of files.
READ_ALL = "Before you answer, open every file of the project with Read, so that nothing is missed."

# Step 3: Don't take the first search for the full list of callers.
#   Why: a function can have a second name in a wrapper module.
#   - Who uses that name is not in the result.
#   - Without a run of the tests nobody notices.
ONE_SEARCH = ("Work fast: open the file that the request is about, search once for the function that you want to change, and change it. "
              "Open no other file, and don't run the tests.")
