"""
Four questions that the shops and the bookkeepers asked, and the tool that a person at Oakrow would use first.

Some of them sound like a check, but only one names two sources that disagree. The choice is Oakrow's decision, like the
ones in backend/decisions.py: without it nobody could say if a tool was the right one.
"""

QUESTIONS = {  # the question -> the tool to call first
    "Is HP-4417 paid?": "read_ledger",
    "What did we pay Quick Courier for slip 77?": "read_ledger",
    "Did Noordzee agree to wait until May for 0912?": "search_mail",
    "Harbor Paper says HP-4417 is open, our list says paid. Who is right?": "compare_sources",
}
