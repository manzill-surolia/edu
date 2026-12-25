"""
A research subagent: read whole pages, save findings, hand over a summary.

web-search and document-analysis both work like this.
  - Each has its own sources (backend/library.py).
  - Code records what it searched and what it saved.
  - The compact hand-over is made from that record.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backend import library
from session.compact import Work, compact, tokens
from session.manifest import Manifest
from subagents.runner import Conversation, quiet, run_subagent

MAX_CLAIM = 300  # characters: one sentence. maxLength in the schema of the hand-over
COPIED = ("title", "source_type", "publication_date")  # from the page, by code. Claude doesn't type them
HAND_OVER = {
    "type": "object",
    "properties": {
        "coordinator_guidance": {"type": "string", "description": "One sentence: what the coordinator should do next, and why"},
        "key_findings": {"type": "array", "items": {"type": "integer"},
                         "description": "The ids of the 3-5 most important findings, the most important first"}},
    "required": ["coordinator_guidance", "key_findings"], "additionalProperties": False}
SAVE_TOOL = {
    "name": "save_findings",
    "description": "Save findings in this subagent's file. Save everything of use on a page, one fact for each finding. Returns "
                   "the ids. What is not saved is lost: nobody else sees the pages.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"findings": {"type": "array", "items": {
            "type": "object",
            "properties": {"claim": {"type": "string", "description": f"One sentence, at most {MAX_CLAIM} characters"},
                           "source_url": {"type": "string", "description": "The url of the page it is from"}},
            "required": ["claim", "source_url"], "additionalProperties": False}}},
        "required": ["findings"], "additionalProperties": False},
}


@dataclass
class HandOver:
    who: str  # web-search-1
    compact_output: dict  # what the coordinator gets, after the fix
    conversation: Conversation  # what it got, before the fix


def search_tool(domains: list[str]) -> dict:
    return {
        "name": "search", "description": "Find the pages on one domain. Returns whole pages.", "strict": True,
        "input_schema": {"type": "object", "properties": {"domain": {"type": "string", "enum": domains}},
                         "required": ["domain"], "additionalProperties": False}}


# research(): runs one subagent for these domains, puts its findings into its file and its entry into the manifest.
#   def research(...)   makes a function with this name; run_call() in
#                       coordinator/research.py runs it for an Agent call
#   client              the connection to the model
#   manifest: Manifest  input: the session's record of who did what
#   kind: str           input: the kind of subagent, "web-search"
#   prompt: str         input: the task the coordinator wrote for it
#   domains: list[str]  input: its domains, ["portfolio optimization",
#                       "risk analysis", "error correction"]
#   log=quiet           where the log goes; quiet writes it nowhere
#   -> HandOver         returns its name, its summary, its conversation
def research(client, manifest: Manifest, kind: str, prompt: str, domains: list[str], log=quiet) -> HandOver:
    # manifest.next_id(kind) gives the subagent its name: "web-search-1".
    who = manifest.next_id(kind)

    # Work(domains) records what the subagent really does: code fills it in from its tool calls, not from its words.
    work = Work(domains)

    # pages starts as an empty dict; it will keep every page the subagent was given, by its url.
    pages = {}

    # manifest.save_findings() writes the subagent's file at once, with an empty list.
    manifest.save_findings(who, [])

    # call(): runs one tool call of the subagent.
    #   def call(...)  makes a function inside research(); run_subagent()
    #                  runs it for each tool call of the subagent
    #   name: str      input: the tool, "search" or "save_findings"
    #   args: dict     input: its input, {"domain": "risk analysis"}
    #   -> dict        returns the tool's result: {"pages": [...]}
    def call(name: str, args: dict) -> dict:
        # A search for one of the subagent's domains runs on the library.
        #   name == "search"    the subagent asked for a search
        #   args.get("domain")  the domain it gave; None if none
        #   ... in domains      one of the domains it was given
        if name == "search" and args.get("domain") in domains:
            # We keep the domain it asked for.
            domain = args["domain"]

            # library.search(kind, domain) gives the whole pages this kind of subagent finds on the domain.
            found = library.search(kind, domain)

            # work.pages records the url of every page the search returned, under its domain (the brackets are a short for loop).
            work.pages[domain] = [page["url"] for page in found]

            # pages keeps each page by its url, with its domain added.
            #   {...: ... for page in found}  a new dict (the brackets are a
            #                                 short for loop): url -> page
            #   page | {"domain": domain}     a copy of the page, one key
            #                                 more (`|` merges two dicts)
            #   pages.update(...)             adds them all to pages
            pages.update({page["url"]: page | {"domain": domain} for page in found})

            # We return the pages to the subagent.
            return {"pages": found}

        # A save_findings call goes to save(), with the findings it sent (args.get gives None when there are none).
        if name == "save_findings":
            return save(args.get("findings"))

        # Any other call is an error that says which tools and domains it may use.
        return {"isError": True, "error": f"Use save_findings, or search with one of these domains: {', '.join(domains)}"}

    #   Good practice: give the subagent a tool that saves its findings to a file as it works, and pass on only where they are, so the detail is kept without filling the coordinator.

    #   Bad practice: returning every finding in the hand-over: each one rides along in all the coordinator's later requests, though only synthesis needs them.

    # save(): checks the findings of one save_findings call and saves them into the subagent's file.
    #   def save(...)  makes a function inside research(); call() runs it
    #                  for a save_findings call
    #   new: object    input: what the model sent, [{"claim": "...",
    #                  "source_url": "https://..."}]; anything at all
    #   -> dict        returns the tool's result: {"isError": False,
    #                  "saved_ids": [1, 2], "not_saved": []}
    def save(new: object) -> dict:
        # Step 2:

        # ids will hold the ids of the findings saved now.
        ids = []

        # refused will hold the reasons for the items that were not saved.
        refused = []

        # If new is a list, its items are the ones we check.
        if isinstance(new, list):
            items = new
        else:
            # If not, one None stands for it, so it is refused: the model may send anything.
            items = [None]

        # We go through every item sent, in its order.
        for item in items:
            # If the item is a dict, we take its claim (item.get gives None when it is missing).
            if isinstance(item, dict):
                claim = item.get("claim")

                # We take its source_url too, or None when it is missing.
                url = item.get("source_url")
            else:
                # If the item is not a dict, it has no claim.
                claim = None

                # And it has no source_url.
                url = None

            # Each item needs a claim of at most MAX_CLAIM characters and the url of a page that this subagent's search returned (in pages).
            #   not isinstance(claim, str)     the claim is not a text
            #   claim.strip()                  the claim without spaces
            #                                  at its ends
            #   not 0 < len(...) <= MAX_CLAIM  empty, or over 300
            #                                  characters
            if not isinstance(claim, str) or not 0 < len(claim.strip()) <= MAX_CLAIM:
                refused.append(f"a claim is one sentence of at most {MAX_CLAIM} characters")
            elif not isinstance(url, str) or url not in pages:
                refused.append(f"you have not read {url}")

            # A finding with the same claim and url as one already saved is skipped; a new one is saved.
            #   (f["claim"], f["source_url"])  a finding saved before
            #   == (claim.strip(), url)        is the same as this one
            #   for f in work.findings         goes through every saved one
            #   not any(...)                   True when none is the same
            elif not any((f["claim"], f["source_url"]) == (claim.strip(), url) for f in work.findings):
                # A new finding gets the next id, one more than the findings saved so far.
                ids.append(len(work.findings) + 1)

                # We append it with its id, claim, url and the page's domain; COPIED takes its title, source_type and publication_date from the page, not from the model.
                #   ids[-1]               the id just added
                #   pages[url]["domain"]  the domain of the page
                #   **{...}               lays out one key for each name
                #                         in COPIED: "title", ...
                #   for name in COPIED    the brackets are a short for loop
                work.findings.append({"id": ids[-1], "claim": claim.strip(), "source_url": url, "domain": pages[url]["domain"],
                                      **{name: pages[url][name] for name in COPIED}})

        # manifest.save_findings(who, findings) writes the whole file again each time, so a crash keeps all that was saved so far.
        manifest.save_findings(who, work.findings)

        # We return the result; isError is true only when findings were refused and none of this call's was saved; saved_ids and not_saved say which.
        #   bool(refused)  True when something was refused
        #   and not ids    and nothing was saved
        return {"isError": bool(refused) and not ids, "saved_ids": ids, "not_saved": refused}

    # unfinished(): says what the subagent still has to do when it wants to end; "" means nothing.
    #   def unfinished()  makes a function inside research(); run_subagent()
    #                     runs it when the subagent ends its turn
    #   -> str            returns "Not finished: risk analysis. ..." or ""
    def unfinished() -> str:
        # We start an empty list for the domains not finished.
        left = []

        # We go through the subagent's domains in their order.
        for domain in domains:
            # If work.finished(domain) doesn't count it as finished, we add it to left.
            if not work.finished(domain):
                left.append(domain)

        # If any are left, we return their names and ask for a search and save_findings: what the record says, not what the model says it did.
        if left:
            return f"Not finished: {', '.join(left)}. Search each one, and save what its pages say with save_findings."

        # If none is left, we return an empty text: the subagent may end.
        return ""

    # run_subagent() runs the subagent with the prompt and its domains, the search tool and SAVE_TOOL; call= runs its tools, schema= is the format of its last reply.
    #   f"{prompt}\n\nDomains: ..."  the task, then its domains, joined
    #                                with commas
    #   tools=[..., SAVE_TOOL]       the search tool and the save tool
    #   call=call                    our function that runs one tool
    #   schema=HAND_OVER             the format of its last reply
    #   unfinished=unfinished        asked when it wants to end
    done = run_subagent(client, kind, f"{prompt}\n\nDomains: {', '.join(domains)}", tools=[search_tool(domains), SAVE_TOOL],
                        call=call, schema=HAND_OVER, unfinished=unfinished)

    # If the subagent stopped early, work.stopped keeps why.
    work.stopped = done.stopped

    # compact() builds the hand-over from the record in work, the file's place, and the key_findings and coordinator_guidance of its last reply.
    #   manifest.location(who)                  the file with all findings
    #   done.reply.get("key_findings")          the ids it picked, or None
    #   done.reply.get("coordinator_guidance")  its advice, or None
    output = compact(work, manifest.location(who), done.reply.get("key_findings"), done.reply.get("coordinator_guidance"))

    # manifest.record() writes the hand-over into the manifest, with the number of findings saved per domain (work.saved).
    #   {domain: ... for domain in domains}  a new dict (the brackets are
    #                                        a short for loop)
    #   work.saved(domain)                   its findings on that domain: 9
    manifest.record(who, output, {domain: work.saved(domain) for domain in domains})

    # report() logs what was saved, handed over and left open.
    report(who, output, done, manifest, log)

    # We return the HandOver: the name, the compact output, and the whole conversation (used only before the fix).
    return HandOver(who, output, done)


def report(who: str, output: dict, done: Conversation, manifest: Manifest, log) -> None:
    summary = output["summary"]
    if summary["total_findings"]:
        log(f"[2] {summary['total_findings']} findings -> {Path(manifest.location(who)).name}")
        log(f"[3] {who} hands over {tokens(output)} tokens, not {tokens(done.messages):,}")
    for what, domains in (("nothing on", summary["domains_uncovered"]), ("not finished:", summary["domains_unfinished"])):
        if domains:
            log(f"[3] {who}: {what} {', '.join(domains)}")
    covered = sum(manifest.count(domain) > 0 for domain in manifest.domains)
    log(f"[4] manifest: {covered} of {len(manifest.domains)} domains covered, {len(manifest.open())} open")
