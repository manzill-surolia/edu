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

    # call_tool(): the one place where a tool runs, so every check is here.
    #   def call_tool(...)  makes a function with this name
    #   self                the SupportDesk object it works on
    #   name: str           input: the tool's name, "change_rate"
    #   args: dict          input: the tool's inputs, {"new_rate": "3.4%"}
    #   -> dict             returns the tool result: ok(...) or fail(...)
    def call_tool(self, name: str, args: dict) -> dict:
        # We give self.case a short name, case.
        case = self.case

        # wrong_input() says what is wrong with the call before anything runs, or ''.
        #   wrong_input(name, args)  the fault: "new_phone is missing"
        #   wrong := ...             names that text, inside the if
        #   if (a text)              true when the text is not empty
        #   return fail(wrong)       the model gets it as an error
        if wrong := wrong_input(name, args):
            return fail(wrong)

        # If a person has the case already (it has a hand-over number), no tool runs any more.
        if case.number:
            return fail(f"A person has this case now, {case.number}. Only the answer to the customer is left.")

        # Inputs such as the name, the detail and the new phone number must stand in the customer's own messages.
        for field in FROM_CUSTOMER:
            # We take the value that the model gave for this field.
            #   args.get(field, "")  the input of this name, "" if missing
            #   .strip()             takes the spaces off both ends
            value = args.get(field, "").strip()

            # A name is checked word by word, any other input as one whole value.
            #   value.split()    the name's words: ["Elena", "Marsh"]
            #   if field == ...  used when the field is the name
            #   else [value]     a list with the one value in it
            parts = value.split() if field == "customer_name" else [value]

            # If a given value is not all in the customer's messages, we return fail(): the model must use their words, or ask.
            #   value              true when the model gave a value
            #   wrote(case, part)  True when the customer wrote this part
            #   for part in parts  goes through the parts
            #   all(...)           True when every part was written
            #   not                turns that around: a part is missing
            if value and not all(wrote(case, part) for part in parts):
                return fail(f"The customer has not written \"{value}\". Use only what stands in their messages, or ask for it.")

        # find_customer runs identify() (Step 2), which makes it certain who is writing.
        if name == "find_customer":
            return identify(case, args["customer_name"], args["detail"], self.log)

        # read_rules needs no customer: it reads the rules about one topic.
        if name == "read_rules":
            # rules.about(topic) returns the rules about that topic, as a list of dicts.
            found = rules.about(args["about"])

            # We add each rule's number and text to case.rules_read, so the proof of Step 4 can name them.
            #   {... for rule in found}  a short for loop that makes a dict
            #   rule["rule"]             the key: the rule's number, "R-4"
            #   rule["text"]             the value: what the rule says
            #   |=                       merges the new dict into rules_read
            case.rules_read |= {rule["rule"]: rule["text"] for rule in found}

            # We return the rules as an ok() result.
            return ok(found)

        # hand_to_person goes to self.hand_over(args), which asks for a proof first.
        if name == "hand_to_person":
            return self.hand_over(args)

        #   Good practice: block tools that read or change records in code until the user is identified, rather than relying on the prompt, since the model may call a tool early.

        #   Bad practice: relying only on a prompt line such as "identify the customer first": a prompt guides the model but doesn't enforce, and one early call changes the wrong record.

        # Step 3:

        # If identify() has not made the customer certain (case.customer is None), no tool that reads or changes a record runs.
        if case.customer is None:
            # The case is marked unclear, so Step 7 counts the answers that still don't settle who is writing.
            case.unclear = True

            # We log that the tool was stopped, and why.
            self.log(f"[3] {name} STOPPED: it is not certain who is writing")

            # fail(...) tells the model to ask for the name and one more detail, then to call find_customer.
            return fail(f"It is not certain who is writing. Ask for the name and {ASK_FOR}, then call find_customer.")

        # rule_against() (Step 6) says why no rule allows this action, or ''; if there is a reason, the action is stopped.
        #   case.customer["customer_id"]  the customer's number, "C-2788"
        #   why := ...                    names the reason, inside the if
        #   if (a text)                   true when there is a reason
        if why := rule_against(name, args, case.customer["customer_id"]):
            # We log that the action was stopped by the rules.
            self.log(f"[6] {name} STOPPED: {why}")

            # We note what was tried in case.stopped, for the hand-over note.
            #   args.values()  the inputs without their names: "3.4%"
            #   ' '.join(...)  puts them into one text, spaces between
            #   plain(...)     keeps it on one line, without < and >
            #   f"{name} ..."  the tool's name first: "change_rate 3.4%"
            #   .append(...)   adds the text at the end of the list
            case.stopped.append(f"{name} {plain(' '.join(args.values()))}")

            # The result is fail(), with the reason and what to do if no other rule decides it.
            result = fail(f"{why} If no other rule decides it, use hand_to_person: not decided by the rules.")
        else:
            # A rule allows it: run_for() runs the tool for the customer the code is certain of.
            result = run_for(case.customer["customer_id"], name, args)

        # self.record() copies what the note may need out of the result.
        self.record(name, args, result)

        # We return the tool result.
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

    # send(): takes one message of the customer and returns the answer.
    #   def send(...)  makes a function with this name
    #   self           the SupportDesk object it works on
    #   message: str   input: what the customer wrote
    #   -> str         returns the answer to the customer, as a text
    def send(self, message: str) -> str:
        # We give self.case a short name, case.
        case = self.case

        # We append the customer's message to case.said, so wrote() can check inputs against it.
        case.said.append(message)

        # If a person has the case, the model stays out of it and the person gets the message.
        if case.number:
            # We find the hand-over note by its number and append the message under "later messages".
            #   case.number[2:]           "H-3" without its "H-": "3"
            #   int(...) - 1              as a number, less one: entry 2
            #   customers.HANDOVERS[...]  the note at that place in the list
            #   .setdefault(..., [])      the note's list of later messages,
            #                             made empty when there is none
            #   .append(plain(message))   adds the message, on one line
            customers.HANDOVERS[int(case.number[2:]) - 1].setdefault("later messages", []).append(plain(message))

            # We tell the customer that a colleague has the case and gets the message too.
            return f"A colleague has your case, {case.number}, and gets this message too."

        # run_agent() is the loop: the model answers the message, and every tool it asks for goes through self.call_tool.
        #   self.client, message      the connection, and the new message
        #   system=SYSTEM             the instructions for the desk
        #   tools=TOOLS               the tools that the model may ask for
        #   call_tool=self.call_tool  our function that runs a tool (no ()
        #                             behind it: we pass it on, not call it)
        #   history=self.messages     the whole conversation so far
        run = run_agent(self.client, message, system=SYSTEM, tools=TOOLS, call_tool=self.call_tool, history=self.messages)

        # If the case was handed over in this run, we return the model's answer, or, if the run broke off, the case number.
        #   case.number      the hand-over's number, "H-1"; '' if none
        #   run.answer       the model's answer to the customer
        #   if run.finished  used when the run came to its end
        #   else f"..."      our own sentence when the run broke off
        if case.number:
            return run.answer if run.finished else f"A colleague takes over. Your case number is {case.number}."

        # If the run broke off, code hands the case over itself with by_code(), and says why.
        if not run.finished:
            return self.by_code(f"the answer broke off: {run.stopped_by}")

        # Only a finished run becomes the history.
        self.messages = run.messages

        #   Good practice: count turns that make no progress in code and hand over after a set number, so the agent doesn't keep asking the same thing forever.

        #   Bad practice: leaving it to the model to notice that it is going in circles: it keeps asking for the same thing, and the customer never reaches someone who can help.

        # Step 7:

        # If it is still not certain who is writing after MOST_QUESTIONS answers, code hands the case over.
        if case.unclear and case.asked == MOST_QUESTIONS:
            # We log how many times it was asked.
            self.log(f"[7] asked {case.asked} times, still not certain: code hands the case over")

            # by_code() hands it over with the proof of "no progress" from proof(), and returns the answer to the customer.
            #   proof(...)         the proof: "asked 2 times who is ..."
            #   "no progress"      the reason for this hand-over
            #   ""                 no words of the customer are needed
            #   self.by_code(...)  writes the note, gives it to a person
            return self.by_code(proof(case, "no progress", ""))

        # Each answer sent while the case is unclear counts as one more question that got no further.
        #   1 if case.unclear else 0  1 while it is unclear, 0 when not
        #   case.asked += ...         adds that number to the count
        case.asked += 1 if case.unclear else 0

        # We return the model's answer.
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
