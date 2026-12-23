"""C3.5: independent searches start in one reply, and no report goes out while a gap has had no search."""

import json
import threading
import unittest

from backend import library, website
from claude_env import ScriptedClient, reply, text, tool_use
from coordinator.before import Before
from coordinator.clock import PretendClock, RealClock
from coordinator.coverage import Coverage
from coordinator.research import Research
from coordinator.spawning import held_back, tools
from demo import scripted_claude as demo
from subagents.runner import AGENTS, system_prompt
from subagents.search import search

AREAS = list(demo.BRIEF.areas)


def run(*coordinator, subagents=None, clock=None) -> tuple[Research, ScriptedClient]:
    """The team after the fix, with these replies of the coordinator. subagents(request) may answer for a subagent."""
    scripted = demo.script(*coordinator, reply("end_turn", text("Done.")), reply("end_turn", text("Done.")))[0]

    def claude(**request):
        own = subagents(request) if subagents and "Agent" not in str(request.get("tools")) else None
        return own or scripted(**request)

    client = ScriptedClient([claude] * 60)
    team = Research(client, demo.BRIEF, clock or PretendClock())
    team.run()
    return team, client


def results(client: ScriptedClient) -> list[list[dict]]:
    """The tool results that the coordinator got, one list for each of its replies."""
    last = [r for r in client.requests if any(t["name"] == "Agent" for t in r.get("tools", []))][-1]
    return [m["content"] for m in last["messages"] if m["role"] == "user" and isinstance(m["content"], list)]


def is_search_for(request: dict, words: str) -> bool:
    return "search_web" in str(request.get("tools")) and words in request["messages"][0]["content"]


def draft(*missing: str, sources=("R-01",)):
    """A reply of synthesis: one statement with these sources, and these gaps."""
    gaps = [{"note": f"Nothing on {name}.", "missing": name} for name in missing]
    return reply("end_turn", text(json.dumps({"statements": [{"text": "It is so.", "source_ids": list(sources)}],
                                              "coverage_gaps": gaps})))


class Test(unittest.TestCase):
    def setUp(self):
        website.PUBLISHED.clear()


class SpawningTest(Test):
    def test_one_search_at_a_time_is_held_back(self):
        team, client = run(demo.start("devices"))
        self.assertEqual(len(client.requests), 3)  # all from the coordinator: no subagent has started
        [answer] = results(client)[0]
        self.assertTrue(answer["is_error"])
        self.assertIn("patient data, liability, daily use", answer["content"])
        self.assertEqual((team.clock.now, team.published), (0, None))

    def test_four_searches_in_one_reply_start_and_their_results_go_back_in_one_message(self):
        _, client = run(demo.start(*AREAS))
        [answers] = results(client)
        self.assertEqual([a["tool_use_id"] for a in answers], [f"search-{area}" for area in AREAS])
        self.assertFalse(any(a["is_error"] for a in answers))

    def test_two_gaps_need_two_searches_in_one_reply_too(self):
        state = Coverage(demo.BRIEF)
        state.open = ["UK", "EU"]
        self.assertIn("EU", held_back(demo.start("UK").content, state)["search-UK"])
        self.assertEqual(held_back(demo.start("UK", "EU").content, state), {})

    def test_synthesis_waits_for_the_searches_it_needs(self):
        both = reply("tool_use", *demo.start(*AREAS).content, *demo.write_report().content)
        team, client = run(both)
        errors = [a["tool_use_id"] for a in results(client)[0] if a["is_error"]]
        self.assertEqual(errors, ["write"])  # the four searches did run
        self.assertEqual((len(team.coverage.findings), team.coverage.report), (10, None))

    def test_a_finished_search_is_not_paid_for_twice(self):
        again = tool_use("again", "Agent", {"subagent_type": "web-search", "covers": "devices", "prompt": "Look once more."})
        team, client = run(reply("tool_use", *demo.start(*AREAS).content, again), demo.start("devices"))
        self.assertEqual([a["is_error"] for a in results(client)[0]], [False] * 4 + [True])
        self.assertTrue(results(client)[1][0]["is_error"])
        self.assertEqual(team.coverage.searches["devices"], 1)

    def test_a_broken_call_is_an_error_and_not_a_crash(self):
        good = {"subagent_type": "web-search", "covers": "devices", "prompt": "Go."}
        for args in (None, {}, "x", good | {"covers": None}, good | {"covers": ["devices"]}, good | {"covers": "whole report"},
                     good | {"prompt": " "}, good | {"subagent_type": "writer"}):
            _, client = run(reply("tool_use", tool_use("a", "Agent", args), tool_use("b", "open_file", {})))
            self.assertEqual([a["is_error"] for a in results(client)[0]], [True, True])


class ClockTest(Test):
    def test_the_same_four_searches_in_turn_and_together(self):
        jobs = [(area, lambda area=area: search(ScriptedClient(demo.script()), f"Find out: {demo.BRIEF.areas[area]}", area))
                for area in AREAS]
        in_turn, together = PretendClock(), PretendClock()
        for job in jobs:
            in_turn.together([job])
        together.together(jobs)
        longest = max(row.seconds for row in together.rows)
        self.assertEqual((in_turn.now, together.now), (8 * 60, longest))
        self.assertEqual(longest, 150)

    def test_with_the_real_clock_four_subagents_work_at_the_same_time(self):
        meeting = threading.Barrier(4, timeout=10)  # opens only when four subagents have started

        def meet(request):
            if "search_web" in str(request.get("tools")) and len(request["messages"]) == 1:
                meeting.wait()

        team, _ = run(demo.start(*AREAS), demo.write_report(), subagents=meet, clock=RealClock())
        self.assertEqual(len(team.coverage.findings), 10)
        self.assertEqual([row.name for row in team.clock.rows], [*AREAS, "synthesis"])


class CoverageTest(Test):
    def test_the_same_request_before_and_after(self):
        for kind, script in ((Before, demo.before()), (Research, demo.after())):
            kind(ScriptedClient(script), demo.BRIEF, PretendClock()).run()
        before, after = website.PUBLISHED
        self.assertEqual((before["minutes"], after["minutes"]), ("9:00", "6:00"))
        self.assertEqual([g["missing"] for g in before["coverage_gaps"]], ["EU"])  # the note was there, and it went out
        self.assertEqual((before["coverage"]["EU"], after["coverage"]["EU"]),
                         ("no source, and nobody looked for one", "3 sources"))
        self.assertEqual(after["statements"][:4], before["statements"])  # nothing of the first searches is lost

    def test_no_report_without_its_searches_or_its_draft(self):
        for replies, why in (((), "still needed for: devices"), ((demo.start(*AREAS),), "has not seen all findings"),
                             ((demo.start(*AREAS), demo.write_report()), "still needed for: EU"),
                             ((demo.start(*AREAS), demo.write_report(), demo.start("EU")), "has not seen all findings")):
            _, client = run(*replies, demo.publish())
            self.assertIn(why, results(client)[-1][0]["content"])
        self.assertEqual(website.PUBLISHED, [])

    def test_a_reply_that_starts_a_subagent_can_not_publish(self):
        together = reply("tool_use", *demo.write_report().content, *demo.publish().content)
        team, client = run(demo.start(*AREAS, "EU"), together)
        self.assertEqual([a["is_error"] for a in results(client)[-1]], [False, True])  # nobody has read this draft yet
        self.assertIsNone(team.published)

    def test_code_finds_a_gap_that_synthesis_forgot(self):
        everything = [i for i, s in library.SOURCES.items() if s["region"] != "EU"]
        team, client = run(demo.start(*AREAS), demo.write_report(), demo.write_report(), demo.publish(),
                           subagents=lambda r: None if r.get("tools") else draft(sources=everything))
        self.assertEqual(team.coverage.open, ["EU"])
        self.assertTrue(results(client)[2][0]["is_error"])  # a second draft doesn't help either
        self.assertIsNone(team.published)

    def test_a_gap_that_synthesis_names_is_searched_even_if_there_are_sources(self):
        team, client = run(demo.start(*AREAS, "EU"), demo.write_report(), demo.publish(),
                           subagents=lambda r: None if r.get("tools") else draft("liability"))
        self.assertEqual(team.coverage.open, ["liability"])
        self.assertIn("liability", results(client)[-1][0]["content"])

    def test_sources_from_elsewhere_do_not_close_the_gap(self):
        wrong = reply("tool_use", tool_use("x", "Agent", {
            "subagent_type": "web-search", "covers": "EU", "prompt": "Find out: who pays when an AI is wrong"}))
        everything = lambda r: None if r.get("tools") else draft(sources=list(library.SOURCES))  # it doesn't name the gap
        for synthesis in (None, everything):
            team, _ = run(demo.start(*AREAS), demo.write_report(), wrong, demo.write_report(), demo.publish(), subagents=synthesis)
            self.assertEqual(team.coverage.open, ["EU"])
            self.assertIsNone(team.published)

    def test_a_gap_that_nobody_can_close_is_named_and_does_not_block_for_ever(self):
        def nothing(request):
            if is_search_for(request, "EU") and len(request["messages"]) == 1:
                return reply("tool_use", tool_use("s", "search_web", {"query": "conformity"}))

        again = (demo.start("EU"), demo.write_report(), demo.publish())
        team, client = run(demo.start(*AREAS), demo.write_report(), *again, demo.start("EU"), demo.publish(), subagents=nothing)
        self.assertIn("still needed for: EU", results(client)[4][0]["content"])  # once more, in other words
        self.assertEqual(team.published["coverage"]["EU"], "searched, nothing found")
        self.assertEqual(team.published["coverage"]["UK"], "4 sources")

    def test_a_search_that_stopped_early_is_not_nothing_found(self):
        for cut in (reply("max_tokens", text('{"findings": [')), reply("refusal"), reply("end_turn"),
                    reply("end_turn", text('{"findings": []}')),  # it never searched
                    reply("end_turn", text('{"findings": [{"claim": "So it is.", "source_id": "R-11"}]}'))):
            again = (demo.start("EU"), demo.publish())
            team, client = run(demo.start(*AREAS), demo.write_report(), *again, *again,
                               subagents=lambda r: cut if is_search_for(r, "EU") else None)
            self.assertTrue(results(client)[2][0]["is_error"])
            self.assertIn("still needed for: EU", results(client)[3][0]["content"])
            self.assertIn("the search stopped early", team.published["coverage"]["EU"])  # after the second try

    def test_a_second_search_that_stopped_early_is_not_hidden_by_the_first(self):
        cut = {"n": 0}

        def second_is_cut(request):
            if is_search_for(request, "who pays") and len(request["messages"]) == 1:
                cut["n"] += 1
                return reply("max_tokens") if cut["n"] == 2 else None
            return None if request.get("tools") else draft("liability", sources=list(library.SOURCES))

        team, _ = run(demo.start(*AREAS, "EU"), demo.write_report(), demo.start("liability"), demo.publish(),
                      subagents=second_is_cut)
        self.assertEqual(team.published["coverage"]["liability"], "2 sources, but its last search stopped early (max_tokens)")

    def test_a_report_that_leaves_out_the_new_sources_goes_back_once(self):
        team, client = run(demo.start(*AREAS, "EU"), demo.write_report(), demo.publish(), demo.write_report(), demo.publish(),
                           subagents=lambda r: None if r.get("tools") else draft(sources=[f"R-{n:02d}" for n in range(1, 11)]))
        self.assertIn("uses no source for: EU", results(client)[2][0]["content"])
        self.assertEqual(team.published["coverage"]["EU"], "sources found, but the report uses none")

    def test_a_draft_without_sources_is_no_report(self):
        for bad in (draft(sources=()), draft(sources=("R-99",)), reply("end_turn", text("Here is my report.")), reply("refusal")):
            team, client = run(demo.start(*AREAS), demo.write_report(), demo.publish(),
                               subagents=lambda r: None if r.get("tools") else bad)
            self.assertTrue(results(client)[1][0]["is_error"])
            self.assertIsNone(team.coverage.report)
            self.assertIsNone(team.published)


class LoopTest(Test):
    def test_a_coordinator_that_stops_publishes_nothing(self):
        for last in (reply("end_turn", text("The report is published.")), reply("end_turn"), reply("max_tokens"), reply("refusal")):
            team, _ = run(demo.start(*AREAS), demo.write_report(), last)
            self.assertIsNone(team.published)
        self.assertEqual(website.PUBLISHED, [])

    def test_a_report_goes_out_once(self):
        twice = reply("tool_use", *demo.publish().content, tool_use("again", "publish_report", {}))
        run(demo.start(*AREAS, "EU"), demo.write_report(), twice)
        self.assertEqual(len(website.PUBLISHED), 1)

    def test_the_start_of_the_conversation_never_changes(self):
        client = ScriptedClient(demo.after())
        Research(client, demo.BRIEF, PretendClock()).run()
        own = [r for r in client.requests if any(t["name"] == "Agent" for t in r.get("tools", []))]
        self.assertEqual(len({json.dumps([r["system"], r["tools"]]) for r in own}), 1)
        self.assertTrue(all(r["messages"][0] == own[0]["messages"][0] for r in own))

    def test_the_agent_files_fit_the_program(self):
        for name in ("research-coordinator", "web-search", "synthesis"):
            prompt = system_prompt(name)
            self.assertTrue(prompt)
            self.assertNotIn("C3.5", prompt)  # the comment stays here
        self.assertIn("tools: Agent(web-search, synthesis)", (AGENTS / "research-coordinator.md").read_text(encoding="utf-8"))
        kinds = tools(demo.BRIEF)[0]["input_schema"]["properties"]["subagent_type"]["enum"]
        self.assertEqual(kinds, ["web-search", "synthesis"])
        self.assertNotIn("seconds", json.dumps(library.search("EU")[0]))  # Claude doesn't see the pretend time


if __name__ == "__main__":
    unittest.main()
