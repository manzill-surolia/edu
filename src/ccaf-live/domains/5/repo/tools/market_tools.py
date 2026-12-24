"""
D5.3 · The research team's tools: three sources about other banks

ask_source() returns what the source has said, unchanged, also when that is an error. errors/error_form.py turns it into one
form before Claude reads it.
"""

from __future__ import annotations

from backend import market
from tools.bank_tools import tool

MOST_TOKENS = 200_000  # what one request of a subagent may hold, with everything it has read so far

TOOLS = {t["name"]: t for t in (
    tool("search_rates", "Search the rate portal for offers of other banks. Returns a list, which can be empty.",
         query="Plain words that name a product, such as savings account. The portal knows no operators such as > or quotes"),
    tool("read_document", "Read a market study from the library, whole or one chapter.",
         document="For example MS-26", chapter="The number of one chapter, or all"),
    tool("read_register", "Read one table of the supervisor's register.", table="For example banks"),
)}


def wrong_input(name: str, args: dict) -> str:
    """What is wrong with a call before any source is asked, or ''."""
    if name not in TOOLS:
        return f"there is no tool {name}"
    return next((f"{field} is missing" for field in TOOLS[name]["input_schema"]["required"]
                 if not isinstance(args.get(field), str) or not args[field].strip()), "")


def ask_source(name: str, args: dict, room: int = MOST_TOKENS):
    """What the source says. A source that doesn't answer raises TimeoutError."""
    if name == "search_rates":
        return market.portal(args["query"])
    if name == "read_register":
        return market.register(args["table"])
    size = market.tokens(args["document"], args["chapter"])
    if size > room:  # look first: the API refuses a request that is longer than the model's context window
        return {"error_code": "REQUEST_TOO_LARGE", "detail": f"{size:,} tokens, and there is room for {room:,}",
                "chapters": market.contents(args["document"])}
    return market.library(args["document"], args["chapter"])
