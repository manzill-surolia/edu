"""
A scripted Claude that reads loan forms, one form in each request.

It reads what the form's text says, and its confidence follows from the text alone: lower for a name it doesn't know, for a digit
that is hidden, and for an amount whose digits and words don't agree. When the scanner has misread a digit and nothing in the
text shows it, this Claude is as sure as ever. It can't know better, and no other reader of this text could.
"""

from __future__ import annotations

import itertools
import json
import re

from backend.loan_forms import in_words, number
from claude_env import reply, text

LIVE_LABELS = 25  # labelled forms of each kind with --live
LIVE_DAY = {"online": 8, "printed": 8, "handwritten": 8}  # and forms of today. Together 99 calls
KNOWN = {"Miller", "Lopez", "Harris", "Turner", "Clark", "Wright", "Baker", "Young", "Foster"}


def sure(words: str, lowest: int, steps: int) -> float:
    """A confidence that looks like chance and is the same in every run."""
    return (lowest + number("confidence", words, steps)) / 100


def read_name(words: str) -> dict:
    known = words.split()[-1].title() in KNOWN
    return {"value": words, "confidence": sure(words, 95, 4) if known else sure(words, 80, 5)}


def read_amount(words: str) -> dict:
    digits, written = re.fullmatch(r"([\d,?]+) \((.+)\)", words).groups()
    options = [int(digits.replace(",", "").replace("?", str(n))) for n in range(10)]
    fits = [option for option in options if in_words(option) == written]
    if fits:
        return {"value": fits[0], "confidence": sure(words, 86, 3) if "?" in digits else sure(words, 93, 6)}
    return {"value": options[0], "confidence": sure(words, 52, 20)}  # digits and words don't agree. It takes the digits


def read_income(words: str) -> dict:
    digits = int(re.sub(r"\D", "", words.replace("?", "0")))
    if "a year" in words:
        return {"value": digits // 12, "confidence": sure(words, 86, 3)}
    return {"value": digits, "confidence": sure(words, 38, 20) if "?" in words else sure(words, 92, 7)}


def read_since(words: str) -> dict:
    month, year = words.replace("?", "0").split("/")
    return {"value": f"{year}-{month}", "confidence": sure(words, 38, 20) if "?" in words else sure(words, 92, 7)}


def reader(**request) -> object:
    form = dict(re.findall(r"^([\w ]+): (.+)$", request["messages"][0]["content"], re.MULTILINE))
    return reply("end_turn", text(json.dumps({"name": read_name(form["Name"]), "amount": read_amount(form["Amount"]),
                                              "income": read_income(form["Monthly income"]), "since": read_since(form["Employed since"])})))


SCRIPT = itertools.repeat(reader)
