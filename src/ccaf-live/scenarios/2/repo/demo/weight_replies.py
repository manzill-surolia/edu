"""For workflow/iterate.py: the task, our answers, and a scripted Claude whose first attempt has two real bugs."""

import json

from claude_env import reply, text

IDEA = ("I need a Python function parse_weight(text) for the office script that imports sellers' price lists. It turns "
        "the weight a seller typed into grams.")
DECISIONS = """A comma is a decimal comma: sellers type 1,5 kg. A number without a unit means grams.
Units are g, kg and lb (1 lb = 453.592 g), in any letter case. Round to the nearest whole gram.
Anything you can't read, and any negative weight, returns None. Don't raise an error."""
EXAMPLES = [("1.2 kg", 1200), ("500g", 500), ("750", 750), ("heavy", None)]
EDGE_CASES = [("1,5 KG", 1500), ("2 LB", 907), ("1.005 kg", 1005), ("-3 kg", None), ("", None)]

# Two bugs that interact: it takes the comma for a thousands separator, and it doesn't know KG or LB. Fix only the
# letter case, and "1,5 KG" goes from None to 15000.
FIRST = '''import re

UNITS = {"g": 1, "kg": 1000, "lb": 453.592, "": 1}

def parse_weight(text):
    found = re.fullmatch(r"\\s*(\\d+(?:\\.\\d+)?)\\s*(kg|g|lb)?\\s*", text.replace(",", ""))
    if not found:
        return None
    return round(float(found[1]) * UNITS[found[2] or ""])
'''
SECOND = '''import re

UNITS = {"g": 1, "kg": 1000, "lb": 453.592, "": 1}

def parse_weight(text):
    found = re.fullmatch(r"\\s*(\\d+(?:[.,]\\d+)?)\\s*(kg|g|lb)?\\s*", text.lower())
    if not found:
        return None
    return round(float(found[1].replace(",", ".")) * UNITS[found[2] or ""])
'''
SCRIPT = [
    reply("end_turn", text("1. Do sellers use a decimal comma, as in 1,5 kg?\n"
                           "2. What does a number without a unit mean?\n"
                           "3. What should I return when I can't read the text?")),
    reply("end_turn", text(json.dumps({"code": FIRST}))),
    reply("end_turn", text(json.dumps({"code": SECOND}))),
]
