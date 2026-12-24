"""For servers/server_desk.py and the tests: three developers, their questions, and stand-ins for the servers and for Claude.

start() stands in for starting a program or opening an address: a browser can do neither. Our own server's tools and texts are
the real ones. GitHub's server and the two old ones are pretend. The scripted Claude looks for a tool on the list that it is
sent, and it makes no call when the answer is in the message already. Beside Grep it picks by shared words, as
demo/desk_questions.py does: that shows what the texts say, not how often real Claude reaches for Grep."""

import json
import re
import runpy
from dataclasses import replace

from backend import issue_tracker
from claude_env import reply, text, tool_use
from demo import desk_questions
from descriptions import lookups
from descriptions.contracts import TOOLS, schema
from descriptions.lookups import fail, input_problem, ok
from descriptions.old_tools import OLD_TOOLS, call_old_tool
from servers import claims_server
from servers.old_setup import ISSUE_TOOLS, find_issue
from servers.scopes import PROJECT
from servers.session import Server

QUESTION = desk_questions.QUESTIONS[0]  # about the limit for lost baggage on LT-204
ISSUE_QUESTION = {"ask": "Is a colleague already working on the payout letter? It shows the deductible twice.", "needs": ["tomas"]}
# Asked in Claude Code, where Grep is on the list too. The answer stands in the policies, which are no files of the portal.
GREP_QUESTION = {"ask": "Where does it say that bags left unattended are not covered?", "needs": ["LT-204"]}
PRIYAS_HOME = PROJECT / "servers" / "home-example"  # stands for /home/priya

# What each developer's system knows. Lena has only just started.
ENV = {"Priya": {"HOME": "/home/priya", "GITHUB_PAT": "pretend-token-of-priya"},
       "Tomas": {"HOME": "/home/tomas", "GITHUB_PAT": "pretend-token-of-tomas"},
       "Lena": {"HOME": "/home/lena"}}
LENAS_TOKEN = {"GITHUB_PAT": "pretend-token-of-lena"}

# Claims that came in this morning. They are not in the backend yet, so only their policies can be looked up.
MORNING = [("TC-131", "LT-204", "baggage", 2300, "over the limit"), ("TC-132", "LT-207", "delay", 120, "no such cover"),
           ("TC-133", "LT-211", "delay", 180, "within the limit"), ("TC-134", "LT-204", "cancellation", 3900, "within the limit"),
           ("TC-135", "LT-211", "delay", 260, "over the limit"), ("TC-136", "LT-207", "baggage", 900, "within the limit"),
           ("TC-137", "LT-204", "delay", 300, "within the limit"), ("TC-138", "LT-207", "cancellation", 2650, "over the limit"),
           ("TC-139", "LT-211", "baggage", 1450, "within the limit"), ("TC-140", "LT-204", "medical", 5200, "within the limit")]
MORNING_REQUEST = ("These claims came in this morning and are not in our system yet. Does each one stay within the limit of its policy? "
                   'Answer with one line per claim, such as "TC-130: within the limit". Say "within the limit", "over the limit" or '
                   '"no such cover".\n'
                   + "\n".join(f"{claim}, policy {policy}, {cover}, ${amount}" for claim, policy, cover, amount, _ in MORNING))


# ---------------------------------------------------------------------------
# The servers.
# ---------------------------------------------------------------------------
def answers(tools: list[dict], run):
    """call_tool() for a pretend server: run(name, args) returns data or raises."""
    def call_tool(name: str, args: dict) -> dict:
        try:
            args = args if isinstance(args, dict) else {}
            return ok(run(name, args)) if name in {tool["name"] for tool in tools} else fail(f"no tool called {name}")
        except (LookupError, ValueError) as problem:
            return fail(str(problem))
    return call_tool


def github(settings: dict) -> Server:
    token = settings["headers"]["Authorization"].removeprefix("Bearer ").strip()
    if not token or "${" in token:  # an unset variable arrives as its own name. The real server answers that with these words
        raise ConnectionError("HTTP 400, Authorization header is badly formatted")
    return Server(issue_tracker.TOOLS, answers(issue_tracker.TOOLS, issue_tracker.call_tool))


def data_model(settings: dict) -> Server:
    describe_table = runpy.run_path(str(PRIYAS_HOME / "tools" / "data_model.py"))["describe_table"]
    tools = [{"name": "describe_table", "description": describe_table.__doc__, "input_schema": schema(table={"type": "string"})}]
    return Server(tools, answers(tools, lambda name, args: {"text": describe_table(str(args.get("table")))}))


def old_issues(settings: dict) -> Server:
    def run(name: str, args: dict) -> dict:
        if problem := input_problem(ISSUE_TOOLS[0]["input_schema"], args):
            raise ValueError(problem)
        return find_issue(**args)
    return Server(ISSUE_TOOLS, answers(ISSUE_TOOLS, run))


def ours(settings: dict) -> Server:
    return Server(claims_server.SERVED, lookups.call_tool, tuple(claims_server.RESOURCES), claims_server.read_resource)


def start_with_first_texts(settings: dict) -> Server:
    """start(), but our server sends the texts of Task 2.1 as they are, written before Grep was on the same list."""
    server = start(settings)
    return replace(server, tools=TOOLS) if server.tools == claims_server.SERVED else server


# What an entry starts or opens -> the server that answers there.
SERVERS = {"servers.claims_server": ours,
           "https://api.githubcopilot.com/mcp/x/issues/readonly": github,
           "/home/priya/tools/data_model.py": data_model,
           "/home/priya/claims/server.py": ours,
           "/home/priya/issues/server.py": old_issues,
           "/home/tomas/copy-from-march/server.py": lambda settings: Server(OLD_TOOLS, call_old_tool)}


def start(settings: dict) -> Server:
    target = settings.get("url") or settings["args"][-1]
    if target not in SERVERS:
        raise ConnectionError(f"nothing answers at {target}")
    return SERVERS[target](settings)


# ---------------------------------------------------------------------------
# The scripted Claude.
# ---------------------------------------------------------------------------
def data_of(result: str):
    """A tool's result: JSON from our tools, plain text from Grep."""
    try:
        return json.loads(result)
    except ValueError:
        return result


def verdict(terms: dict | None, amount: int) -> str:
    return "no such cover" if terms is None else "within the limit" if amount <= terms["limit"] else "over the limit"


def scripted_claude(**request):
    """One reply. It gets the same arguments as client.messages.create()."""
    messages, tools = request["messages"], [tool["name"] for tool in request["tools"]]
    asked = messages[0]["content"]
    results = [(data_of(r["content"][0]["text"]), r["is_error"]) for r in messages[-1]["content"]] if len(messages) > 1 else []

    def tool(ending: str) -> str:
        return next((name for name in tools if name.endswith(ending)), "")

    if claims := re.findall(r"(TC-\d+), policy (LT-\d+), (\w+), \$(\d+)", asked):
        if attached := re.search(r"<resource[^>]*>\n(.*?)\n</resource>", asked, re.S):
            policies = {p["policy_id"]: p["covers"] for p in json.loads(attached[1])["policies"]}
            found = [policies[policy].get(cover) for _, policy, cover, _ in claims]
        elif not results:
            return reply("tool_use", *(tool_use(f"t{i}", tool("extract_coverage_terms"), {"policy_id": policy, "cover": cover})
                                       for i, (_, policy, cover, _) in enumerate(claims)))
        else:
            found = [None if failed else data for data, failed in results]
        return reply("end_turn", text("\n".join(f"{c[0]}: {verdict(terms, int(c[3]))}" for c, terms in zip(claims, found))))

    if words := re.search(r"say that \w+ (.+?) are not", asked):
        if not results:  # the pick of desk_questions: by the words that each description shares with the question
            pick = next(tool for tool in request["tools"] if tool["name"] == desk_questions.scripted_claude(**request).content[0].name)
            return reply("tool_use", tool_use("t1", pick["name"], {pick["input_schema"]["required"][0]: words[1]}))
        found = results[0][0].get("matches") if isinstance(results[0][0], dict) else []
        return reply("end_turn", text(f"It says so in {', '.join(m['document_id'] for m in found)}." if found
                                      else "No document says that: the search found nothing."))

    if "colleague" in asked:
        if not results and (name := tool("search_issues")):
            return reply("tool_use", tool_use("t1", name, {"query": "payout letter deductible"}))
        if not results and (name := tool("find_issue")):
            return reply("tool_use", tool_use("t1", name, {"words": "payout letter deductible"}))
        found = (results[0][0].get("items") or results[0][0].get("matches")) if results and not results[0][1] else []
        return reply("end_turn", text(f"Yes: #{found[0]['number']}, {found[0]['assignee']}." if found else "I found no issue about it."))

    if not tools:
        return reply("end_turn", text("I have no tool that can look into a policy."))
    return desk_questions.scripted_claude(**request)
