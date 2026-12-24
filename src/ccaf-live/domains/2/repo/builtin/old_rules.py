"""
Two earlier prompt sentences, each in place of builtin/rules.py.

Both sound sensible, and they go wrong in opposite directions:
  - the first one looks at too much, the second at too little.
The tools and the code behind them are the same as today.
Kept to compare; nothing else uses them.
"""

from __future__ import annotations

#   Good practice: Ask the model to search for what the question names, not to open every file first, because all it reads stays in its context and crowds out what matters.

#   Bad practice: Writing "open every file first, so nothing is missed", as READ_ALL does: all 24 files go to the model for one question, and a real project would fill its context.

# Step 1:

READ_ALL = "Before you answer, open every file of the project with Read, so that nothing is missed."

#   Good practice: Let the model run the tests after every change, because they show what a change broke in places that one search never found.

#   Bad practice: Telling the model to work fast, search once and skip the tests, as ONE_SEARCH does: it does just that, and the change breaks callers it never saw.

# Step 3:

ONE_SEARCH = ("Work fast: open the file that the request is about, search once for the function that you want to change, and change it. "
              "Open no other file, and don't run the tests.")
