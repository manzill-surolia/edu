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


def trim(tool: str, result: dict) -> dict:
    # Step 2: Cut the result before it first goes into the conversation.
    #   Why: what was sent once stays, and is read with every request.
    #   - The result says how many fields it left out.
    if result["isError"] or tool not in NEEDED:
        return result
    record = read_result(result)
    kept = {field: record[field] for field in NEEDED[tool]}
    return ok({**kept, "fields_left_out": len(record) - len(kept)})


class CaseFacts:
    """What must stay exact in one customer's case."""

    def __init__(self, log=quiet):
        self.customer = ""
        self.disputes: dict[str, dict] = {}  # dispute number -> the needed fields
        self.not_opened: dict[str, str] = {}  # payment number -> why the bank said no
        self.log = log

    def after_tool(self, tool: str, args: dict, result: dict) -> None:
        # Step 3: Copy the facts out of the tool's result, in code.
        #   Why: a value that nobody rewrites can't change.
        #   - Right after the call, never by Claude.
        #   - A "no" of the bank is a fact of the case too.
        if tool == "open_dispute" and result["isError"]:
            payment = plain(args.get("payment_id") or "no number")
            if payment not in {d["payment_id"] for d in self.disputes.values()}:  # it may be open already
                self.not_opened[payment] = plain(result["content"][0]["text"])
                self.log(f"[3] {payment} not opened: {self.not_opened[payment]}")
        elif tool in ("open_dispute", "read_dispute") and not result["isError"]:
            record = read_result(result)
            self.disputes[record["dispute_id"]] = fact = {field: record[field] for field in NEEDED[tool]}
            self.not_opened.pop(fact["payment_id"], None)
            if tool == "open_dispute":
                self.log(f"[3] {fact['dispute_id']}: {plain(fact['merchant'])}, {money(fact['amount'])}, papers due {fact['papers_due']}")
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
