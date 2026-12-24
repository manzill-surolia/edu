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


# We define research(): it runs one subagent for these domains, puts its findings into its file and its entry into the manifest, and returns a HandOver (-> HandOver).
def research(client, manifest: Manifest, kind: str, prompt: str, domains: list[str], log=quiet) -> HandOver:
    # manifest.next_id(kind) gives the subagent its name, e.g. web-search-1; Work(domains) records what it really does; pages starts empty.
    who, work, pages = manifest.next_id(kind), Work(domains), {}

    # manifest.save_findings() writes the subagent's file at once, with an empty list.
    manifest.save_findings(who, [])

    # We define call(): it runs one tool call of the subagent and returns the result as a dict (-> dict).
    def call(name: str, args: dict) -> dict:
        # A search for one of the subagent's domains runs on the library.
        if name == "search" and args.get("domain") in domains:
            # We keep the domain it asked for.
            domain = args["domain"]

            # library.search(kind, domain) gives the whole pages this kind of subagent finds on the domain.
            found = library.search(kind, domain)

            # work.pages records the url of every page the search returned, under its domain.
            work.pages[domain] = [page["url"] for page in found]

            # pages keeps each page by its url, with its domain added (`|` merges two dicts).
            pages.update({page["url"]: page | {"domain": domain} for page in found})

            # The subagent gets the pages.
            return {"pages": found}

        # A save_findings call goes to save(), with the findings it sent.
        if name == "save_findings":
            return save(args.get("findings"))

        # Any other call is an error that says which tools and domains it may use.
        return {"isError": True, "error": f"Use save_findings, or search with one of these domains: {', '.join(domains)}"}

    #   Good practice: give the subagent a tool that saves its findings to a file as it works, and pass on only where they are, so the detail is kept without filling the coordinator.

    #   Bad practice: returning every finding in the hand-over: each one rides along in all the coordinator's later requests, though only synthesis needs them.

    # We define save(): it checks and saves the findings of one save_findings call into the subagent's file, and returns the tool's result as a dict (-> dict).
    def save(new: object) -> dict:
        # Step 2:

        # ids will hold the ids of the findings saved now, refused the reasons for those that were not.
        ids, refused = [], []

        # We go through every item sent; if new is not a list, one None stands for it, so it is refused.
        for item in new if isinstance(new, list) else [None]:
            # We take the item's claim and source_url; an item that is not a dict gives (None, None).
            claim, url = (item.get("claim"), item.get("source_url")) if isinstance(item, dict) else (None, None)

            # Each item needs a claim of at most MAX_CLAIM characters and the url of a page that this subagent's search returned (in pages).
            if not isinstance(claim, str) or not 0 < len(claim.strip()) <= MAX_CLAIM:
                refused.append(f"a claim is one sentence of at most {MAX_CLAIM} characters")
            elif not isinstance(url, str) or url not in pages:
                refused.append(f"you have not read {url}")

            # A finding with the same claim and url as one already saved is skipped; a new one is saved.
            elif not any((f["claim"], f["source_url"]) == (claim.strip(), url) for f in work.findings):
                # A new finding gets the next id, one more than the findings saved so far.
                ids.append(len(work.findings) + 1)

                # We append it with its id, claim, url and the page's domain; COPIED takes its title, source_type and publication_date from the page, not from the model.
                work.findings.append({"id": ids[-1], "claim": claim.strip(), "source_url": url, "domain": pages[url]["domain"],
                                      **{name: pages[url][name] for name in COPIED}})

        # manifest.save_findings(who, findings) writes the whole file again each time, so a crash keeps all that was saved so far.
        manifest.save_findings(who, work.findings)

        # isError is true only when findings were refused and none of this call's was saved; saved_ids and not_saved say which.
        return {"isError": bool(refused) and not ids, "saved_ids": ids, "not_saved": refused}

    # We define unfinished(): it says what the subagent still has to do when it wants to end, as text (-> str); "" means nothing.
    def unfinished() -> str:
        # left lists the subagent's domains that work.finished() doesn't count as finished.
        left = [d for d in domains if not work.finished(d)]

        # If any are left, we name them and ask for a search and save_findings; otherwise an empty text.
        return f"Not finished: {', '.join(left)}. Search each one, and save what its pages say with save_findings." if left else ""

    # run_subagent() runs the subagent with the prompt and its domains, the search tool and SAVE_TOOL; call= runs its tools, schema= is the format of its last reply.
    done = run_subagent(client, kind, f"{prompt}\n\nDomains: {', '.join(domains)}", tools=[search_tool(domains), SAVE_TOOL],
                        call=call, schema=HAND_OVER, unfinished=unfinished)

    # If the subagent stopped early, work.stopped keeps why.
    work.stopped = done.stopped

    # compact() builds the hand-over from the record in work, the file's place, and the key_findings and coordinator_guidance of its last reply.
    output = compact(work, manifest.location(who), done.reply.get("key_findings"), done.reply.get("coordinator_guidance"))

    # manifest.record() writes the hand-over into the manifest, with the number of findings saved per domain (work.saved).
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
