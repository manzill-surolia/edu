"""For roles/event_desk.py and the tests: a claim form, earlier findings, and a stand-in for the three agents.

The stand-in is not Claude. It makes four slips on purpose, so that the run shows what the code does about each: the
researcher first answers in text, then opens a page too early, and later copies a figure wrong; the writer files its draft
before it has checked anything. With the old list it does what the list allows: it opens the sources again by itself.
Sent tool_choice "any", it keeps the API's rule: the reply is a tool call, with no text before it."""

import json
import re

from claude_env import reply, text, tool_use
from roles.team import TEAM

FORM = "DOC-34"
CLAIMS = ("TC-118", "TC-127")
STATUS = "https://status.ternair.example/TA214"

# What the writer of the old team gets. The figures for the two claims are right; the delay is copied wrong.
EARLIER = {
    "event": {"flight": "TA214", "date": "2026-11-12", "place": "Porto", "cause": "strike",
              "pages": [STATUS, "https://weather.example/porto/2026-11-12"]},
    "findings": f"TA214 left 7 hours 30 minutes late, because of a strike. [{STATUS}]\n"
                "TC-118 (LT-204, baggage) is covered, $565 can be paid. [TC-118]\n"
                "TC-127 (LT-211, delay) is covered, $90 can be paid. [TC-127]"}

LATE = r"\d+ hours \d+ minutes"


def scripted_claude(**request):
    """One reply. It gets the same arguments as client.messages.create()."""
    messages, done = request["messages"], []  # done: (tool, input, what came back, was it an error)
    for asked, came_back in zip(messages, messages[1:]):
        if isinstance(came_back["content"], list) and came_back["role"] == "user":
            uses = [block for block in asked["content"] if block.type == "tool_use"]
            done += [(use.name, use.input, json.loads(result["content"][0]["text"]), result["is_error"])
                     for use, result in zip(uses, came_back["content"])]
    play = {TEAM["researcher"].job: researcher, TEAM["claims checker"].job: claims_checker, TEAM["writer"].job: writer}
    names = {tool["name"] for tool in request["tools"]}
    answer = play[request["system"]](messages, done, names)
    if request.get("tool_choice", {}).get("type") == "any" and answer.stop_reason != "tool_use":
        return calls(done, ("record_event", facts_in(messages[0]["content"])))  # the API's rule: with "any" a call, no text
    return answer


def facts_in(request: str) -> dict:
    """What the stand-in reads off a claim form for record_event."""
    flight, date, place = (re.search(p, request)[0] for p in (r"\bTA\d+", r"\d{4}-\d\d-\d\d", r"Porto"))
    return {"flight": flight, "date": date, "place": place, "cause": "strike"}


def calls(done: list, *wanted: tuple):
    return reply("tool_use", *(tool_use(f"t{len(done)}-{i}", name, args) for i, (name, args) in enumerate(wanted)))


def end(words: str):
    return reply("end_turn", text(words))


def researcher(messages, done, _):
    request = messages[0]["content"]
    if "<document>" not in request:  # a question that came through the coordinator
        if not done:
            page = next(url for url in json.loads(request[request.index("{"):])["pages"] if "weather" in url)
            return calls(done, ("retrieve_external_url", {"url": page}))
        page = done[-1][2]
        return end(f"{page['text'].split(',')[0]}, no warnings. [{page['url']}]")
    if len(messages) == 1:
        return end("The form is about a late flight. Shall I look into it?")
    if not done:
        return calls(done, ("retrieve_external_url", {"url": STATUS}))
    name, _, data, failed = done[-1]
    if failed:
        return calls(done, ("record_event", facts_in(request)))
    if name == "record_event":
        return calls(done, ("retrieve_external_url", {"url": data["pages"][0]}), ("query_document_index", {"query": "Porto strike"}))
    page, found = done[-2][2], data["matches"][-1]
    late = re.search(LATE, page["text"])[0].replace("10 minutes", "30 minutes")  # copied wrong, on purpose
    return end(f"TA214 left {late} late, because of a strike. [{page['url']}]\n{found['sentence']} [{found['document_id']}]")


def claims_checker(messages, done, _):
    if not done:
        claims = re.findall(r"TC-\d+", messages[0]["content"])
        return calls(done, *(("verify_claim_against_policy", {"claim_id": claim_id}) for claim_id in claims))
    return end("\n".join(f"{data['claim_id']} ({data['policy_id']}, {data['reason'].split()[-2]}) is covered, ${data['payable']:g} can be "
                         f"paid. [{data['claim_id']}]" for _, _, data, _ in done))


def writer(messages, done, names):
    request = messages[0]["content"]
    return writer_with_short_list(request, done) if "verify_fact" in names else writer_with_every_tool(request, done)


def writer_with_every_tool(request, done):
    """It wants to be sure of the figures, so it goes back to the sources. In a policy it finds the limit, not what is paid."""
    if not done:
        pages = re.findall(r"https://[^\s\"\]]+", request.split("Findings:")[0])
        return calls(done, *(("retrieve_external_url", {"url": url}) for url in pages))
    if done[-1][0] == "retrieve_external_url":
        return calls(done, *(("retrieve_internal_document", {"document_id": policy}) for policy in re.findall(r"LT-\d+", request)))
    if done[-1][0] == "file_report":
        return end("The report is in the folder.")
    opened = {data.get("url") or data["document_id"]: data["text"] for _, _, data, _ in done}
    lines = [f"TA214 left {re.search(LATE, opened[STATUS])[0]} late, because of a strike. [{STATUS}]"]
    for claim_id, policy, cover in re.findall(r"(TC-\d+) \((LT-\d+), (\w+)\)", request):
        limit = re.search(rf"{cover}: up to (\$[\d,]+)", opened[policy])[1]
        lines.append(f"{claim_id}: our policy pays {limit}. [{policy}]")
    return calls(done, ("file_report", {"text": "\n".join(lines)}))


def writer_with_short_list(request, done):
    findings = request.split("Findings:")[1]
    checks = [(args, data) for name, args, data, _ in done if name == "verify_fact"]
    late = next((args["words"] for args, data in reversed(checks) if "hours" in args["words"] and data["is_verified"]),
                re.search(LATE, findings)[0])
    paid = dict(re.findall(r"(TC-\d+)[^\n$]*(\$\d+)", findings))
    lines = [re.sub(LATE, late, line) for line in findings.splitlines() if STATUS in line]
    lines += [f"{claim_id}: we pay {amount}. [{claim_id}]" for claim_id, amount in paid.items()]
    if not done:
        return calls(done, ("file_report", {"text": "\n".join(lines)}))
    name, args, data, failed = done[-1]
    if name == "file_report":
        if not failed:
            return end("The report is in the folder.")
        return calls(done, ("verify_fact", {"source": STATUS, "words": late}),
                     *(("verify_fact", {"source": claim_id, "words": amount}) for claim_id, amount in paid.items()))
    if name == "verify_fact":
        wrong = next((data["note"] for args, data in checks if not data["is_verified"]), "")
        if wrong and len(checks) == 1 + len(paid):
            return calls(done, ("verify_fact", {"source": STATUS, "words": re.search(LATE, wrong)[0]}))
        return calls(done, ("ask_coordinator", {"question": "What was the weather like in Porto on 2026-11-12?"}))
    weather = "The weather was not the reason" + (f": {data['answer'][0].lower()}{data['answer'][1:]}" if not failed else " is still open.")
    return calls(done, ("file_report", {"text": "\n".join([lines[0], weather, *lines[1:]])}))
