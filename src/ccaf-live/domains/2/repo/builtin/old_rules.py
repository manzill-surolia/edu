"""
Two earlier prompt sentences, each in place of builtin/rules.py.

Both sound sensible, and they go wrong in opposite directions:
  - the first one looks at too much, the second at too little.
The tools and the code behind them are the same as today.
Kept to compare; nothing else uses them.
"""

from __future__ import annotations

# Step 1: The old way: reading all files upfront, so that nothing is missed.
#
#   To answer "What does pay_claim do, step by step?", the old prompt had Claude open every file of the project first. In the scripted run all 24 files go to Claude, 12,558 characters, and most of that text has nothing to do with the question. The answer can still be right, but this portal is small: a real one has hundreds of files.
#
#   Good practice: Ask Claude to search for what the question names, not to open every file first, because all it reads stays in its context and crowds out what matters.
#   Bad practice: Writing "open every file first, so nothing is missed", as READ_ALL does: all 24 files go to Claude for one question, and a real project would fill its context.
#
#   There is no fix in this step: it only shows the problem, and Step 2 is the fix. READ_ALL is the old sentence, which work(client, request, rules=READ_ALL, names=LOOK) puts in the prompt in place of RULES.
# One sentence that sounds careful, and sends Claude every file before it knows what to look for.
READ_ALL = "Before you answer, open every file of the project with Read, so that nothing is missed."

# Step 3: The old way: search once, and miss the callers that come through wrapper modules.
#
#   Issue #7 says that the payout letter shows the deductible twice. The old prompt said: search once, change it, open no other file, run no tests. The search for amount_lines finds the letter, but portal/wording.py hands that function on as money_block and money_text, and the statement and the reminder use only those names. So the quick change looks right, and three tests fail.
#
#   Good practice: Let Claude run the tests after every change, because they show what a change broke in places that one search never found.
#   Bad practice: Telling Claude to work fast, search once and skip the tests, as ONE_SEARCH does: Claude does just that, and the change breaks callers it never saw.
#
#   There is no fix in this step: it only shows the problem, and Step 4 is the fix. ONE_SEARCH is the old sentence, which work(client, request, rules=ONE_SEARCH) puts in the prompt in place of RULES.
# One Grep, one change, and no run of the tests with Bash, which is the one thing that would show what broke.
ONE_SEARCH = ("Work fast: open the file that the request is about, search once for the function that you want to change, and change it. "
              "Open no other file, and don't run the tests.")
