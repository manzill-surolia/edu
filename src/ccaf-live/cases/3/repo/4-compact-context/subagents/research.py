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


def research(client, manifest: Manifest, kind: str, prompt: str, domains: list[str], log=quiet) -> HandOver:
    """Run one subagent for these domains. Its findings go into its file, its entry into the manifest."""
    who, work, pages = manifest.next_id(kind), Work(domains), {}
    manifest.save_findings(who, [])

    def call(name: str, args: dict) -> dict:
        if name == "search" and args.get("domain") in domains:
            domain = args["domain"]
            found = library.search(kind, domain)
            work.pages[domain] = [page["url"] for page in found]
            pages.update({page["url"]: page | {"domain": domain} for page in found})
            return {"pages": found}
        if name == "save_findings":
            return save(args.get("findings"))
        return {"isError": True, "error": f"Use save_findings, or search with one of these domains: {', '.join(domains)}"}

    def save(new: object) -> dict:
        # Step 2: Keep findings preserved externally for synthesis to access: save them to a file while the subagent works.
        #
        #   web-search-1 read pages with 24 findings in them; if all 24 went to the coordinator they would ride along in each of its requests, and only synthesis ever needs them all.
        #
        #   Good practice: give the subagent a tool that saves its findings to a file as it works, and pass on only where they are, so the detail is kept without filling the coordinator.
        #   Bad practice: returning every finding in the hand-over: each one rides along in all the coordinator's later requests, though only synthesis needs them.
        #
        #   The fix is the tool save_findings, which writes each finding to the subagent's own file: save(new) inside research(client, manifest, kind, prompt, domains, log).
        # ids lists the findings this call saved; refused says why the others were not, so Claude can correct them.
        ids, refused = [], []
        # Each item needs a claim of at most MAX_CLAIM characters and the url of a page that this subagent's search returned.
        for item in new if isinstance(new, list) else [None]:
            claim, url = (item.get("claim"), item.get("source_url")) if isinstance(item, dict) else (None, None)
            if not isinstance(claim, str) or not 0 < len(claim.strip()) <= MAX_CLAIM:
                refused.append(f"a claim is one sentence of at most {MAX_CLAIM} characters")
            elif not isinstance(url, str) or url not in pages:
                refused.append(f"you have not read {url}")
            elif not any((f["claim"], f["source_url"]) == (claim.strip(), url) for f in work.findings):
                # A new finding gets the next id, and COPIED takes its title, source_type and publication_date from the page, not from Claude.
                ids.append(len(work.findings) + 1)
                work.findings.append({"id": ids[-1], "claim": claim.strip(), "source_url": url, "domain": pages[url]["domain"],
                                      **{name: pages[url][name] for name in COPIED}})
        # manifest.save_findings(who, findings) writes the whole file again each time, so a crash keeps all that was saved so far.
        manifest.save_findings(who, work.findings)
        # isError is true only when findings were refused and none of this call's was saved.
        return {"isError": bool(refused) and not ids, "saved_ids": ids, "not_saved": refused}

    def unfinished() -> str:
        left = [d for d in domains if not work.finished(d)]
        return f"Not finished: {', '.join(left)}. Search each one, and save what its pages say with save_findings." if left else ""

    done = run_subagent(client, kind, f"{prompt}\n\nDomains: {', '.join(domains)}", tools=[search_tool(domains), SAVE_TOOL],
                        call=call, schema=HAND_OVER, unfinished=unfinished)
    work.stopped = done.stopped
    output = compact(work, manifest.location(who), done.reply.get("key_findings"), done.reply.get("coordinator_guidance"))
    manifest.record(who, output, {domain: work.saved(domain) for domain in domains})
    report(who, output, done, manifest, log)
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
