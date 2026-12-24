"""For agent/explorer.py and the tests: a stand-in for Claude that traces the login flow.

It is not Claude, and it proves nothing about how Claude explores. It follows a fixed plan of six rounds and then writes
its answer from the tool results it was really sent. So if a loop drops a result, the answer has a hole.

The three wordings are the same exploration. Only a sentence or the end of a reply differs, as it can from run to run."""

import re

from claude_env import reply, text, tool_use

STEPS = [  # the function, and what the answer says about it
    ("web/login.py", "login", "reads the form"),
    ("accounts/sign_in.py", "sign_in", "runs the checks"),
    ("accounts/users.py", "find_by_email", "reads a row"),
    ("accounts/passwords.py", "matches", "compares hashes"),
    ("accounts/sessions.py", "open_session", "adds a row"),
    ("storage/database.py", "run", "sends SQL to SQLite"),
]
HELPERS = ("accounts/users.py", "accounts/passwords.py", "accounts/sessions.py")
HALFWAY = {
    "early word": "Summary so far: login.py calls sign_in.py.",
    "no word": "sign_in() uses three helpers. I read all three.",
}
AGAIN = [r"\.run\(", r"run\(", r"db\.run"]  # one search, in slightly different words


def results_in(messages: list[dict]) -> str:
    return "\n".join(part["content"] for m in messages if m["role"] == "user" and isinstance(m["content"], list) for part in m["content"])


def claude(wording: str = "early word"):
    """The replies of one conversation: "early word", "no word", or "cut off" (the answer hits max_tokens)."""
    def next_reply(**request):
        messages = request["messages"]
        seen, turn = results_in(messages), sum(m["role"] == "assistant" for m in messages) + 1
        call = lambda n, name, **given: tool_use(f"t{turn}-{n}", name, given)  # noqa: E731
        if turn == 1:
            return reply("tool_use", text("I start at the endpoint."), call(1, "Grep", pattern='"/login"'))
        if turn == 2:
            return reply("tool_use", call(1, "Read", file_path="web/login.py"))
        if turn == 3:
            return reply("tool_use", call(1, "Read", file_path="accounts/sign_in.py"))
        if turn == 4:
            return reply("tool_use", text(HALFWAY.get(wording, HALFWAY["no word"])),
                         *[call(n, "Read", file_path=file) for n, file in enumerate(HELPERS, 1)])
        if turn == 5:  # the result says that the middle of users.py is left out, and how to get it
            missing = re.search(r"Read (\S+) with offset (\d+)", seen)
            rest = [call(1, "Read", file_path=missing[1], offset=int(missing[2]))] if missing else []
            return reply("tool_use", *rest, call(2, "Grep", pattern=r"db\.run\("))
        if turn == 6:
            return reply("tool_use", call(1, "Read", file_path="storage/database.py"))
        if turn == 7:
            found = [step for step in STEPS if f"def {step[1]}(" in seen]
            answer = "\n".join(f"{n}. {file}: {name}() {does}" for n, (file, name, does) in enumerate(found, 1))
            if wording == "cut off":
                return reply("max_tokens", text(answer[:answer.index("4. ") + 10]))
            return reply("end_turn", text(answer))
        return reply("tool_use", text("I check the database calls once more."), call(1, "Grep", pattern=AGAIN[(turn - 8) % len(AGAIN)]))
    return next_reply


def never_ends(**request):
    """Asks for the same search in every round."""
    turn = len(request["messages"])
    return reply("tool_use", text("One more search."), tool_use(f"t{turn}", "Grep", {"pattern": AGAIN[turn % len(AGAIN)]}))
