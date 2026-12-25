"""
Two earlier prompt sentences, each in place of builtin/rules.py.

Both sound sensible, and they go wrong in opposite directions:
  - the first one looks at too much, the second at too little.
The tools and the code behind them are the same as today.
Kept to compare; nothing else uses them.
"""

from __future__ import annotations

# Step 1:

# READ_ALL is the first of the two earlier sentences: it tells the model to open every file with Read before it answers.
READ_ALL = "Before you answer, open every file of the project with Read, so that nothing is missed."

# Step 3:

# ONE_SEARCH is the second: it tells the model to search once, change the function, open no other file and skip the tests.
#   ( ... )      the brackets let one text run over two lines
#   "..." "..."  two texts side by side, nothing between them: Python
#                joins them into one text
ONE_SEARCH = ("Work fast: open the file that the request is about, search once for the function that you want to change, and change it. "
              "Open no other file, and don't run the tests.")
