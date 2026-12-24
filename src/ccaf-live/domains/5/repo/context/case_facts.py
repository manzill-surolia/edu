"""Cut each look-up to the fields a case needs; keep the facts in a block.

trim() stands between a tool and the conversation.
  - CaseFacts copies amounts and days out of the tools' results.
  - It writes them as a short text that Claude reads, never writes,
    so no amount can get vague.
"""

from __future__ import annotations

from backend import bank
from tools.bank_tools import call_tool, ok, read_result

# What the support desk needs of each record.
# Everything else stays in the bank's system, and read_field can fetch it.
NEEDED = {
    "read_account": ("account_id", "customer_id", "customer_name", "balance", "overdraft_limit", "last_salary", "last_salary_on", "loan_id"),
    "read_payment": ("payment_id", "merchant", "merchant_city", "merchant_category", "amount", "booked_on", "status", "dispute_until"),
    "open_dispute": ("dispute_id", "payment_id", "merchant", "amount", "papers_due", "status"),
    "read_dispute": ("dispute_id", "payment_id", "merchant", "amount", "papers_due", "status"),
}


NOT_READ = " (could not be read again)"


def quiet(line: str) -> None:
    """The default log: say nothing."""


def money(amount: float) -> str:
    return f"${amount:,.2f}"


def plain(value) -> str:
    """A value from outside, on one line and without < and >, so it can't close the block or open another one."""
    return " ".join(str(value).replace("<", "(").replace(">", ")").split())


# Called as return trim(name, result) in LongCase.use_tool (context/long_case.py), after every call.
# In Claude Code, a PostToolUse hook can do the same: its updatedToolOutput replaces what Claude sees.
def trim(tool: str, result: dict) -> dict:
    # Step 2: Trim verbose tool outputs to only relevant fields before they accumulate in context.
    #
    #   A tool result that goes into the conversation stays there, and is sent again with every later request. The look-up of payment T-7301 has 40 fields and the desk needs 8 of them, so whole tool results accumulate in context and consume tokens disproportionately to their relevance.
    #
    #   Good practice: cut each tool result down to the fields the task needs before Claude sees it, because a tool result stays in the history and is sent again each turn.
    #   Bad practice: passing whole tool results into the conversation: the unused fields are sent again with every request, use up tokens and push aside what matters.
    #
    #   So the result is cut right after the call, before Claude first sees it, and it says how many fields it left out: trim(tool, result) keeps only the fields that NEEDED[tool] names.
    # An error, or a tool that has no list in NEEDED, goes on unchanged.
    if result["isError"] or tool not in NEEDED:
        return result
    # read_result(result) turns the tool result back into the whole record, all of its fields.
    record = read_result(result)
    # Only the fields NEEDED[tool] names are kept; every other one stays in the bank's system, and read_field can fetch it.
    kept = {field: record[field] for field in NEEDED[tool]}
    # ok({...}) is the cut result; fields_left_out tells Claude that there is more, should it need it.
    return ok({**kept, "fields_left_out": len(record) - len(kept)})


class CaseFacts:
    """What must stay exact in one customer's case."""

    def __init__(self, log=quiet):
        self.customer = ""
        self.disputes: dict[str, dict] = {}  # dispute number -> the needed fields
        self.not_opened: dict[str, str] = {}  # payment number -> why the bank said no
        self.log = log

    def after_tool(self, tool: str, args: dict, result: dict) -> None:
        # Step 3: Extract and persist structured issue data into a separate context layer, copied by code.
        #
        #   Progressive summarization risks condensing numerical values and dates into vague summaries: retold a few times, "D-501, $412.00, papers due 2026-05-11" becomes "a dispute about a trip". Elena Marsh has three disputes in one talk, so this is one of the multi-issue sessions where each dispute's number, amount, due date and status must stay exact.
        #
        #   Good practice: copy exact numbers, dates and ids from tool results into a facts store in code, so they stay exact however often the talk is summarized.
        #   Bad practice: leaving exact amounts and dates to Claude's summaries: each retelling can round or drop them, and later answers quote the blurred version.
        #
        #   So code copies those values out of the tool's result the moment it comes back, never Claude, and keeps them in CaseFacts, apart from the conversation: CaseFacts.after_tool(tool, args, result) runs after every call.
        # A refused open_dispute is a fact of the case too: the bank's reason is kept, unless that payment has a dispute already.
        if tool == "open_dispute" and result["isError"]:
            payment = plain(args.get("payment_id") or "no number")
            if payment not in {d["payment_id"] for d in self.disputes.values()}:  # it may be open already
                self.not_opened[payment] = plain(result["content"][0]["text"])
                self.log(f"[3] {payment} not opened: {self.not_opened[payment]}")
        # A dispute opened or read: its NEEDED fields go into self.disputes under its number, word for word from the record.
        elif tool in ("open_dispute", "read_dispute") and not result["isError"]:
            record = read_result(result)
            self.disputes[record["dispute_id"]] = fact = {field: record[field] for field in NEEDED[tool]}
            self.not_opened.pop(fact["payment_id"], None)
            if tool == "open_dispute":
                self.log(f"[3] {fact['dispute_id']}: {plain(fact['merchant'])}, {money(fact['amount'])}, papers due {fact['papers_due']}")
        # A read_account result gives the customer's name and number for the top of the block.
        elif tool == "read_account" and not result["isError"]:
            record = read_result(result)
            self.customer = f"{plain(record['customer_name'])}, {record['customer_id']}"

    def read_again(self) -> list[str]:
        """Ask the bank for every dispute as it is now. Returns what has changed. No call to Claude is needed for this."""
        changed = []
        for dispute_id, old in list(self.disputes.items()):
            args = {"dispute_id": dispute_id}
            result = call_tool("read_dispute", args)
            self.after_tool("read_dispute", args, result)
            new = self.disputes[dispute_id]
            if result["isError"]:
                self.disputes[dispute_id] = {**old, "status": old["status"].removesuffix(NOT_READ) + NOT_READ}
            elif new != old:
                changed.append(f"{dispute_id} is now {new['status']}")
        return changed

    def block(self) -> str:
        """The facts as text. Code adds up the total and finds the first day, so Claude has nothing to work out."""
        lines = [f"today: {bank.today()}"] + ([f"customer: {self.customer}"] if self.customer else [])
        lines += [f"{number}: {plain(d['merchant'])}, {money(d['amount'])}, payment {d['payment_id']}, papers due {d['papers_due']}, {d['status']}"
                  for number, d in self.disputes.items()]
        lines += [f"NOT OPENED {payment}: {why}" for payment, why in self.not_opened.items()]
        still_open = [d for d in self.disputes.values() if d["status"].startswith("open")]
        if still_open:
            first = min(still_open, key=lambda d: d["papers_due"])
            lines.append(f"open: {len(still_open)}, {money(sum(d['amount'] for d in still_open))} in total, "
                         f"first papers due {first['papers_due']} for {first['dispute_id']}")
        return "\n".join(["<case_facts>", *lines, "</case_facts>"])
