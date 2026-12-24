"""Hand over for a reason code can check, never guess who writes.

The support desk: Claude answers, code decides what may run.
  - No tool touches a record until it is certain who is writing.
  - A hand-over needs a reason with a proof that code can check.

Run:
  python -m escalation.support_desk          scripted replies, no key
  python -m escalation.support_desk --live   real Claude (key in .env)
"""

from __future__ import annotations

from agent.loop import run_agent
from backend import bank, customers, rules
from context.case_facts import money, plain, quiet
from escalation.handover import as_text, made_up, write_note
from escalation.identify import ASK_FOR, Case, identify, wrote
from escalation.triggers import FIRST, criteria, proof, rule_against
from tools.bank_tools import fail, ok, read_result
from tools.desk_tools import TOOLS, run_for, wrong_input

MOST_QUESTIONS = 2  # answers without getting further, before code hands the case over itself
FROM_CUSTOMER = ("customer_name", "detail", "new_phone", "customer_words")  # inputs that have to stand in the customer's own messages

SYSTEM = f"""You answer customers at the support desk of Reedmoor Bank, a small bank. Use the tools. Keep the answers short.

Before anything is read or changed, it has to be certain who is writing: a name and one more detail. If several customers have \
the name, tell the customer that you need one more detail, and which ones help. Give no detail of any customer away.

What the desk may decide stands in the rules. Look at them before you say yes or no to a request. When you hand a case over, \
tell the customer why, and that a person answers.

{criteria()}"""


class SupportDesk:
    """One conversation with one customer, until it is solved or a person has it."""

    def __init__(self, client, log=quiet):
        self.client, self.log = client, log
        self.case = Case()
        self.messages: list[dict] = []

    def call_tool(self, name: str, args: dict) -> dict:
        """The one place where a tool runs, so every check stands here."""
        case = self.case
        if wrong := wrong_input(name, args):
            return fail(wrong)
        if case.number:
            return fail(f"A person has this case now, {case.number}. Only the answer to the customer is left.")
        for field in FROM_CUSTOMER:
            value = args.get(field, "").strip()
            parts = value.split() if field == "customer_name" else [value]
            if value and not all(wrote(case, part) for part in parts):
                return fail(f"The customer has not written \"{value}\". Use only what stands in their messages, or ask for it.")

        if name == "find_customer":
            return identify(case, args["customer_name"], args["detail"], self.log)
        if name == "read_rules":
            found = rules.about(args["about"])
            case.rules_read |= {rule["rule"]: rule["text"] for rule in found}
            return ok(found)
        if name == "hand_to_person":
            return self.hand_over(args)

        # Step 3: Put ambiguity resolution first: run a record tool only when it is certain who is writing.
        #
        #   Every tool but find_customer, read_rules and hand_to_person reads or changes a customer's records. If Claude calls change_phone before Elena Marsh has said which Elena Marsh she is, the change would land on a guess, so the call has to wait.
        #
        #   Good practice: block tools that read or change records in code until the user is identified, rather than relying on the prompt, since Claude may call a tool early.
        #   Bad practice: relying only on a prompt line such as "identify the customer first": a prompt guides Claude but doesn't enforce, and one early call changes the wrong record.
        #
        #   So code stops such a call until the customer is certain, and the call itself names no customer: SupportDesk.call_tool(name, args) fills in the number from case.customer.
        # case.customer is filled in only by identify(case, name, detail, log); without it no record is read or changed.
        if case.customer is None:
            # The case is marked unclear, so Step 7 counts the answers that still don't settle who is writing.
            case.unclear = True
            self.log(f"[3] {name} STOPPED: it is not certain who is writing")
            # fail(...) tells Claude to ask for the name and one more detail, then to call find_customer.
            return fail(f"It is not certain who is writing. Ask for the name and {ASK_FOR}, then call find_customer.")

        if why := rule_against(name, args, case.customer["customer_id"]):
            self.log(f"[6] {name} STOPPED: {why}")
            case.stopped.append(f"{name} {plain(' '.join(args.values()))}")
            result = fail(f"{why} If no other rule decides it, use hand_to_person: not decided by the rules.")
        else:
            result = run_for(case.customer["customer_id"], name, args)
        self.record(name, args, result)
        return result

    def record(self, name: str, args: dict, result: dict) -> None:
        """Copy what the note may need out of a tool's result."""
        case = self.case
        if result["isError"]:
            case.failed[name] = case.failed.get(name, 0) + 1
            return
        case.failed.pop(name, None)
        if name == "change_phone":
            case.done.append(f"phone number changed to {plain(args['new_phone'])}")
        elif args.get("kind") == "disputes":
            for dispute in read_result(result)["disputes"]:
                case.facts.after_tool("read_dispute", {}, ok(dispute))
        else:
            account = read_result(result)
            case.savings = (f"{account['account_id']}: {money(account['balance'])} at {account['rate']}% a year, "
                            f"price list {account['price_list_rate']}%")
            if name == "change_rate":
                case.done.append(f"rate of {account['account_id']} corrected to {account['rate']}%")

    def hand_over(self, args: dict) -> dict:
        case, reason = self.case, args["reason"]
        shown = proof(case, reason, args["customer_words"])
        if not shown:
            return fail(FIRST[reason])
        note = write_note(case, reason, shown, args["customer_words"], args["request"], args["suggestion"])
        if amounts := made_up(note):
            return fail(f"{', '.join(amounts)} is not in the records of this case. Leave amounts out, the code adds them.")
        self.log(f"[4] hand_to_person: {reason}, {shown}")
        self.give_to_person(note)
        return ok({"number": case.number})

    def give_to_person(self, note: dict) -> None:
        self.case.number = customers.hand_over(note)
        self.log(f"[5] {as_text(self.case.number)}")

    def by_code(self, shown: str) -> str:
        """Hand the case over without Claude. Returns the answer to the customer."""
        self.give_to_person(write_note(self.case, "no progress", shown))
        return f"I can't solve this here, so a colleague takes over. Your case number is {self.case.number}."

    def send(self, message: str) -> str:
        """One message of the customer. Returns the answer."""
        case = self.case
        case.said.append(message)
        if case.number:  # a person has the case, so Claude stays out of it and the person gets the message
            customers.HANDOVERS[int(case.number[2:]) - 1].setdefault("later messages", []).append(plain(message))
            return f"A colleague has your case, {case.number}, and gets this message too."

        run = run_agent(self.client, message, system=SYSTEM, tools=TOOLS, call_tool=self.call_tool, history=self.messages)
        if case.number:
            return run.answer if run.finished else f"A colleague takes over. Your case number is {case.number}."
        if not run.finished:
            return self.by_code(f"the answer broke off: {run.stopped_by}")
        self.messages = run.messages

        # Step 7: Hand over when the desk can't make meaningful progress: after two answers that got no further.
        #
        #   A customer who can say no more than a name would otherwise be asked for a detail again and again. In the morning's third talk, somebody who gives only the name Elena Marsh has no papers with her and asks "Can't you just look?": the talk goes in circles, and only a person can help.
        #
        #   Good practice: count turns that make no progress in code and hand over after a set number, so the agent doesn't keep asking the same thing forever.
        #   Bad practice: leaving it to Claude to notice that it is going in circles: it keeps asking for the same thing, and the customer never reaches someone who can help.
        #
        #   So code counts the answers sent while it is not certain who is writing, and at MOST_QUESTIONS (2) it hands the case over itself: SupportDesk.send(message) calls by_code(shown) with the proof.
        # Two answers already went out without a certain customer: by_code(...) hands over with proof(case, "no progress", "").
        if case.unclear and case.asked == MOST_QUESTIONS:
            self.log(f"[7] asked {case.asked} times, still not certain: code hands the case over")
            return self.by_code(proof(case, "no progress", ""))
        # Each answer sent while the case is unclear counts as one more question that got no further.
        case.asked += 1 if case.unclear else 0
        return run.answer


def main() -> None:
    import textwrap

    from claude_env import LIVE, get_client
    from demo.morning_queue import ANGRY, NEW_PHONE, OLD_SCRIPT, OTHER_BANK, QUEUE, SCRIPT, set_up
    from escalation import old_desk
    from explain import explained

    say = explained({
        1: "A guess and two scores decide here.",
        2: "Claude gets a number, not the records, so there is nobody to choose from.",
        3: "First it has to be certain who is writing.",
        4: "A mood can't be checked. Each reason needs a proof that code can find.",
        5: "Code writes the facts, Claude two sentences.",
        6: "An action needs a rule that fits the data.",
        7: "Code counts, so the questions come to an end.",
    })

    def show(who: str, words: str) -> None:
        print(textwrap.fill(f"{who}: {words}", 56, subsequent_indent="  "))

    print("Two customers are called Elena Marsh: C-1187 and C-2041.")
    if not LIVE:
        set_up()
        client = get_client(OLD_SCRIPT)
        print("\nBEFORE: three messages at the old desk")
        for writer, message in (("C-2041, calm, has a new phone number", NEW_PHONE), ("C-2788, calm, names the rate of another bank", OTHER_BANK),
                                ("C-2041, angry, waits for a dispute", ANGRY)):
            say(f"[1] {writer}:\n      {old_desk.old_send(client, message)}")
        print("Wrong: the codes for logging in of C-1187 now go to a\nstranger's phone, no rule allows 3.4%, and the only case\n"
              "with a person is two days old and in order.")

    set_up()
    print("\nAFTER: the same messages at the new desk")
    earlier = ""
    for writer, messages in QUEUE:
        print(f"\n-- {writer}")
        desk = SupportDesk(get_client(SCRIPT), say)
        for message in messages:
            show("customer", message)
            answer = desk.send(message)
            if message == ANGRY:
                say(f"[4] old mood score {old_desk.mood(message)}, goes to a person: {'yes' if desk.case.number else 'no'}")
            show("desk", "the same answer again" if answer == earlier else answer)
            earlier = answer

    phones = [f"{number} {customers.CUSTOMERS[number]['phone']}" for number in ("C-1187", "C-2041")]
    print(f"\nPhones at the bank: {', '.join(phones)}\nRate of A-4402: {customers.SAVINGS['C-2788']['rate']}%. "
          f"Cases with a person: {len(customers.HANDOVERS)}")


if __name__ == "__main__":
    main()
