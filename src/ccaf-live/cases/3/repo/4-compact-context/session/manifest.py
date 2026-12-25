"""
The session folder: full findings per subagent, and the manifest.

projects/<session>/
  web-search-1_findings_full.json   everything one subagent saved
  subagent_findings_manifest.json   who did what, hand-overs, what is open

Code writes both. The coordinator's context can fill up or get lost:
the state of the research is here.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

RESEARCHERS = ("web-search", "document-analysis")  # each kind reads other sources, so each may look once
SCHEMA = Path(__file__).resolve().parents[1] / ".claude" / "schemas" / "subagent_output_compact.json"


def write_json(path: Path, data: object) -> None:
    """Write to a second file, then rename it. A crash can't leave half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def kind_of(who: str) -> str:
    """web-search-2 is a web-search."""
    return who.rpartition("-")[0]


class Manifest:
    """One research session. Opening it again after a crash gives the same state: it is read from the files."""

    def __init__(self, root: Path | str, session_id: str, topic: str, domains: tuple[str, ...]):
        self.root, self.session_id, self.topic, self.domains = Path(root), session_id, topic, domains
        self.folder = f"projects/{session_id}"
        self.path = self.root / self.folder / "subagent_findings_manifest.json"
        self.outputs: dict[str, dict] = {}  # subagent -> its entry in the manifest
        self.last_decision = ""
        if self.path.is_file():
            self.load()

    # --- the full findings, one file for each subagent

    def location(self, who: str) -> str:
        return f"{self.folder}/{who}_findings_full.json"

    def save_findings(self, who: str, findings: list[dict]) -> None:
        write_json(self.root / self.location(who), findings)

    def read_findings(self, location: object) -> list[dict]:
        """All findings of one file. Only a file that the manifest names can be read, whatever path Claude asks for."""
        if location not in self.locations():
            raise ValueError(f"no findings at {location!r}. There are: {', '.join(self.locations()) or 'none yet'}")
        return json.loads((self.root / str(location)).read_text(encoding="utf-8"))

    def locations(self) -> list[str]:
        return [entry["compact_output"]["external_reference"]["storage_location"] for entry in self.outputs.values()]

    # --- who did what

    def next_id(self, kind: str) -> str:
        return next(who for n in range(1, len(self.outputs) + 2) if (who := f"{kind}-{n}") not in self.outputs)

    #   Good practice: record each subagent's coverage in a file the moment it hands over, because in a long session the model can misremember what is already done.

    #   Bad practice: relying on the coordinator's memory of a long session: it can call a domain uncovered that already has findings, and send the work out twice.

    # record(): writes one subagent's hand-over into the manifest the moment it hands over, and saves the file.
    #   def record(...)       makes a function with this name; research()
    #                         in subagents/research.py runs it
    #   self                  the Manifest object it works on
    #   who: str              input: the subagent, "web-search-1"
    #   compact_output: dict  input: the hand-over compact() built
    #   findings_by_domain    input: each domain -> its number of
    #                         findings, {"risk analysis": 9}
    #   -> None               returns nothing: it writes the file
    def record(self, who: str, compact_output: dict, findings_by_domain: dict[str, int]) -> None:
        # Step 4:

        # self.outputs keeps the subagent's summary (compact_output) and its number of findings per domain, under its name (who).
        self.outputs[who] = {"compact_output": compact_output, "findings_by_domain": findings_by_domain}

        # last_decision says which subagent was started for which domains, for whoever reads the manifest next: "start web-search-1 for: portfolio optimization, ...".
        #   ', '.join(findings_by_domain)  the dict's keys, the domains,
        #                                  joined with commas
        self.last_decision = f"start {who} for: {', '.join(findings_by_domain)}"

        # Manifest.save() writes the file at once, with coverage_status: the domains covered, those with nothing found, those still open; the file remembers, not the model.
        self.save()

    def save(self) -> None:
        covered = [d for d in self.domains if self.count(d)]
        write_json(self.path, {
            "session_id": self.session_id, "research_topic": self.topic, "subagent_outputs": self.outputs,
            "coordinator_state": {
                "last_decision": self.last_decision, "completed_subagent_tasks": len(self.outputs),
                "coverage_status": {"domains_with_coverage": covered, "nothing_found": self.gaps(),
                                    "remaining_research_required": self.open()}}})

    def load(self) -> None:
        """Read the state of an earlier run. An entry that doesn't fit its schema or its file is left out: do it again."""
        import jsonschema

        check = jsonschema.Draft7Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            topic, entries = data["research_topic"], dict(data["subagent_outputs"])
        except (KeyError, TypeError, ValueError) as problem:
            raise ValueError(f"{self.path} can't be read ({problem}). Delete the folder {self.folder} to start again") from None
        if topic != self.topic:
            raise ValueError(f"{self.folder} belongs to another topic: {topic}. Delete the folder or change the session's name")
        for who, entry in entries.items():
            compact_output = entry.get("compact_output") if isinstance(entry, dict) else None
            if check.is_valid(compact_output) and compact_output["external_reference"]["storage_location"] == self.location(who):
                self.take_back(who, compact_output)
        self.last_decision = data.get("coordinator_state", {}).get("last_decision", "")

    def take_back(self, who: str, compact_output: dict) -> None:
        """One subagent's work from an earlier run. It counts only when its file is there, with all the findings."""
        try:
            findings = json.loads((self.root / self.location(who)).read_text(encoding="utf-8"))
            found = [finding["domain"] for finding in findings]
        except (OSError, KeyError, TypeError, ValueError):
            return
        summary = compact_output["summary"]
        if len(found) == summary["total_findings"]:
            asked = summary["domains_covered"] + summary["domains_uncovered"] + summary["domains_unfinished"]
            self.outputs[who] = {"compact_output": compact_output, "findings_by_domain": {d: found.count(d) for d in asked}}

    # --- what is covered, what is open

    def count(self, domain: str) -> int:
        """How many findings all subagents have saved on one domain."""
        return sum(entry["findings_by_domain"].get(domain, 0) for entry in self.outputs.values())

    def finished_by(self, domain: str) -> list[str]:
        """The subagents that looked at a domain to the end, whether they found something or not."""
        return [who for who, entry in self.outputs.items() if domain in entry["findings_by_domain"]
                and domain not in entry["compact_output"]["summary"]["domains_unfinished"]]

    def kinds_done(self, domain: str) -> set[str]:
        return {kind_of(who) for who in self.finished_by(domain)}

    def open(self) -> list[str]:
        """No findings yet, and at least one kind of subagent has not looked."""
        return [d for d in self.domains if not self.count(d) and len(self.kinds_done(d)) < len(RESEARCHERS)]

    def gaps(self) -> list[str]:
        """Everybody has looked, and there is nothing. That is a result, and the report says so."""
        return [d for d in self.domains if not self.count(d) and d not in self.open()]

    #   Good practice: check each new subagent start against the written record of finished work, and answer a repeat with where the findings already are.

    #   Bad practice: trusting the coordinator not to repeat itself: late in a long session it restarts a finished search, and the same pages are read and paid for twice.

    # refusal(): says why this subagent would only repeat work; "" means go ahead.
    #   def refusal(...)    makes a function with this name; repeats() in
    #                       coordinator/research.py runs it before a start
    #   self                the Manifest object it works on
    #   kind: str           input: the kind of subagent, "web-search"
    #   domains: list[str]  input: the domains asked for: ["error
    #                       correction"]
    #   -> str              returns the refusal, "web-search-1 has finished
    #                       error correction: ...", or ""
    def refusal(self, kind: str, domains: list[str]) -> str:
        # Step 6:

        # We start an empty list for each (subagent, domain) pair where a subagent of the same kind has already finished the domain.
        done = []

        # We go through the domains asked for, in their order.
        for domain in domains:
            # We go through the subagents that looked at this domain to the end (self.finished_by), in the manifest's order.
            for who in self.finished_by(domain):
                # Only a subagent of the same kind counts (kind_of(who) is "web-search" for web-search-1): another kind reads other sources, so it may still look.
                if kind_of(who) == kind:
                    done.append((who, domain))

        # With no such subagent, the start goes ahead.
        if not done:
            return ""

        # found gives each pair its number of findings, from findings_by_domain in the manifest.
        #   {pair: ... for pair in done}  a new dict (the brackets are a
        #                                 short for loop): pair -> number
        #   self.outputs[pair[0]]         the entry of the subagent, who
        #   ["findings_by_domain"]        its number of findings per domain
        #   [pair[1]]                     the number for this domain: 6
        found = {pair: self.outputs[pair[0]]["findings_by_domain"][pair[1]] for pair in done}

        # We start an empty list for one line per pair.
        there = []

        # We go through the pairs with their numbers; (who, domain), n fills three names from each item.
        for (who, domain), n in found.items():
            # If the subagent found something (n is not 0), we name the number and self.location(who), the file the findings are in.
            if n:
                what_it_found = f"{n} findings in {self.location(who)}"
            else:
                # If not, we say that it found nothing.
                what_it_found = "it found nothing"

            # We add the line: who finished the domain, then what it found.
            there.append(f"{who} has finished {domain}: " + what_it_found)

        # The answer joins those lines with "; " and adds what is still open (self.open()), so the coordinator sends the next subagent there.
        #   '; '.join(there)        the lines, with "; " between them
        #   ', '.join(self.open())  the open domains: "hybrid protocols"
        #   or 'nothing'            when no domain is open
        return f"{'; '.join(there)}. Still open: {', '.join(self.open()) or 'nothing'}"
