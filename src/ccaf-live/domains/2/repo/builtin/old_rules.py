"""
D2.5 · Two sentences that stood in the prompt before, each in place of builtin/rules.py

Both sound sensible, and they go wrong in opposite directions: the first one looks at too much, the second one at too
little. The tools and the code behind them are the same as today. Kept to compare; nothing else uses them.
"""

from __future__ import annotations

# Step 1: Opens every file, so that none is missed. The answer can be right, but the text of all files goes to Claude,
# and most of it has nothing to do with the question. This project is small, and a real one has hundreds of files.
READ_ALL = "Before you answer, open every file of the project with Read, so that nothing is missed."

# Step 3: Takes the first search for the full list. A function can have a second name in a wrapper module, and who
# uses that one is not in the result. Without a run of the tests nobody notices.
ONE_SEARCH = ("Work fast: open the file that the request is about, search once for the function that you want to change, and change it. "
              "Open no other file, and don't run the tests.")
