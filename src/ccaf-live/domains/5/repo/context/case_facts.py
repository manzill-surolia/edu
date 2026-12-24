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


#   Good practice: cut each tool result down to the fields the task needs before the model sees it, because a tool result stays in the history and is sent again each turn.

#   Bad practice: passing whole tool results into the conversation: the unused fields are sent again with every request, use up tokens and push aside what matters.

# We define trim(): it cuts one tool result (a dict) down to the NEEDED fields; LongCase.use_tool calls it after every call (in Claude Code a PostToolUse hook can do the same).
def trim(tool: str, result: dict) -> dict:
    # Step 2:

    # If the result is an error, or NEEDED has no list for this tool, we return the result as it came.
    if result["isError"] or tool not in NEEDED:
        return result

    # read_result(result) turns the tool result's JSON text back into the whole record, a dict with all of its fields.
    record = read_result(result)

    # We keep only the fields NEEDED[tool] names (the braces are a short for loop that builds a dict); the rest stays in the bank, and read_field can fetch it.
    kept = {field: record[field] for field in NEEDED[tool]}

    # ok() wraps the kept fields as a tool result (`**kept` lays the dict out); fields_left_out counts what was cut, so the model knows there is more.
    return ok({**kept, "fields_left_out": len(record) - len(kept)})


class CaseFacts:
    """What must stay exact in one customer's case."""

    def __init__(self, log=quiet):
        self.customer = ""
        self.disputes: dict[str, dict] = {}  # dispute number -> the needed fields
        self.not_opened: dict[str, str] = {}  # payment number -> why the bank said no
        self.log = log

    #   Good practice: copy exact numbers, dates and ids from tool results into a facts store in code, so they stay exact however often the talk is summarized.

    #   Bad practice: leaving exact amounts and dates to the model's summaries: each retelling can round or drop them, and later answers quote the blurred version.

    # We define after_tool(): after each tool call it copies the exact facts of the result (tool, args, result) into this CaseFacts, and returns nothing (-> None).
    def after_tool(self, tool: str, args: dict, result: dict) -> None:
        # Step 3:

        # If open_dispute failed (result["isError"]), the bank said no, and we note which payment and why.
        if tool == "open_dispute" and result["isError"]:
            # We take the payment number from args with get(), or "no number" if it is missing, and plain() puts it on one safe line.
            payment = plain(args.get("payment_id") or "no number")

            # The dispute may be open already, so only if none of self.disputes has this payment (the braces are a short for loop that builds a set) do we note it.
            if payment not in {d["payment_id"] for d in self.disputes.values()}:
                # We store the bank's reason, the text of the error result, in self.not_opened under the payment number.
                self.not_opened[payment] = plain(result["content"][0]["text"])

                # We write a line to the log that the payment was not opened, and why.
                self.log(f"[3] {payment} not opened: {self.not_opened[payment]}")

        # A dispute opened or read: its NEEDED fields go into self.disputes under its number, word for word from the record.
        elif tool in ("open_dispute", "read_dispute") and not result["isError"]:
            # read_result(result) turns the tool result back into the dispute's whole record, a dict.
            record = read_result(result)

            # We copy the NEEDED fields word for word into self.disputes under the dispute number, and also call that dict fact (two names, one dict).
            self.disputes[record["dispute_id"]] = fact = {field: record[field] for field in NEEDED[tool]}

            # The payment now has a dispute, so pop() takes it out of self.not_opened (None: no error if it was never there).
            self.not_opened.pop(fact["payment_id"], None)

            # If the dispute was just opened, we log its number, shop, amount (money() writes it as $1,234.00) and papers-due day.
            if tool == "open_dispute":
                self.log(f"[3] {fact['dispute_id']}: {plain(fact['merchant'])}, {money(fact['amount'])}, papers due {fact['papers_due']}")

        # A read_account result gives the customer's name and number for the top of the block.
        elif tool == "read_account" and not result["isError"]:
            # read_result(result) turns the tool result back into the account's whole record, a dict.
            record = read_result(result)

            # We keep the customer's name and number as one f-string in self.customer, for the top of the facts block.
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
