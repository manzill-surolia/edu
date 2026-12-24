"""Who gets which server, no secret in the team's file, all tools on one list, and the catalog says what the tools say.

GitHub's server and the old ones are stand-ins (demo/server_sessions.py). `python -m servers.try_server` starts the real ones."""

import json
import unittest

from backend import documents, issue_tracker, store
from claude_env import ScriptedClient
from demo.server_sessions import (ENV, GREP_QUESTION, ISSUE_QUESTION, LENAS_TOKEN, MORNING, MORNING_REQUEST, PRIYAS_HOME, QUESTION,
                                  SERVERS, scripted_claude, start, start_with_first_texts, verdict)
from descriptions.check import check_tools, pulls
from descriptions.contracts import TOOLS
from descriptions.lookups import call_tool, read_result
from servers import claims_server
from servers.claims_server import CATALOG, read_resource
from servers.old_setup import OLD_HOMES, find_issue
from servers.scopes import PROJECT, documented, load, secret_findings, servers_for, variables_in
from servers.server_desk import SYSTEM, ask, came_back, in_claude_code, outcome, verdicts
from servers.session import Session

TEAM = load(PROJECT / ".mcp.json")
PRIYA = load(PRIYAS_HOME / ".claude.json")
LENA = ENV["Lena"] | LENAS_TOKEN


class Fresh(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = ScriptedClient([scripted_claude] * 30)
        self.lena = Session(servers_for(TEAM, {}, LENA), start)
        self.priya = Session(servers_for(TEAM, PRIYA, ENV["Priya"]), start)


class ScopeTest(unittest.TestCase):
    def test_everyone_has_the_teams_servers_and_only_priya_her_own(self):
        self.assertEqual({name: e.scope for name, e in servers_for(TEAM, PRIYA, ENV["Priya"]).items()},
                         {"claims": "project", "github": "project", "data-model": "user"})
        self.assertEqual(list(servers_for(TEAM, {}, ENV["Lena"])), ["claims", "github"])
        self.assertNotIn("data-model", (PROJECT / ".mcp.json").read_text(encoding="utf-8"))

    def test_with_the_same_name_one_whole_entry_wins(self):
        def won(own: dict):
            entry = servers_for(TEAM, own, LENA, "/home/lena/portal")["github"]
            return entry.scope, entry.settings
        mine = {"command": "mine"}
        self.assertEqual(won({"mcpServers": {"github": mine}})[0], "project")
        local = {"mcpServers": {"github": mine}, "projects": {"/home/lena/portal": {"mcpServers": {"github": {"command": "trial"}}}}}
        self.assertEqual(won(local), ("local", {"command": "trial"}))  # no url and no headers of the team's entry are left in it
        self.assertEqual(won({"projects": {"/another/project": {"mcpServers": {"github": mine}}}})[0], "project")

    def test_a_missing_variable_is_named_and_its_text_is_sent_as_it_stands(self):
        github = servers_for(TEAM, {}, ENV["Lena"])["github"]
        self.assertEqual((github.missing, github.settings["headers"]["Authorization"]), (("GITHUB_PAT",), "Bearer ${GITHUB_PAT}"))
        self.assertEqual(servers_for(TEAM, {}, LENA)["github"].missing, ())

    def test_a_default_fills_in_only_when_the_variable_is_not_set(self):
        for env, command in (({}, "python"), ({"LARKWAY_PYTHON": "python3"}, "python3"), ({"LARKWAY_PYTHON": ""}, "")):
            self.assertEqual(servers_for(TEAM, {}, env)["claims"].settings["command"], command)

    def test_the_programs_in_the_files_exist(self):
        self.assertTrue((PROJECT / (TEAM["mcpServers"]["claims"]["args"][1].replace(".", "/") + ".py")).is_file())
        self.assertTrue((PRIYAS_HOME / PRIYA["mcpServers"]["data-model"]["args"][0].partition("}/")[2]).is_file())


class SecretTest(unittest.TestCase):
    def test_no_file_of_the_project_holds_a_secret(self):
        self.assertEqual(secret_findings(TEAM["mcpServers"]) + secret_findings(PRIYA["mcpServers"]), [])
        self.assertEqual(secret_findings(OLD_HOMES["Priya"]["mcpServers"]), ["issues env.GITHUB_TOKEN is plain text"])

    def test_a_secret_is_found_wherever_it_is_written(self):
        for settings in ({"env": {"API_KEY": "abc"}}, {"env": {"GITHUB_PAT": "abc"}}, {"headers": {"Authorization": "Bearer abc"}},
                         {"headers": {"Authorization": "Bearer ${PART}abc"}}, {"env": {"API_KEY": "${API_KEY:-abc}"}},
                         {"args": ["--token", "abc"]}, {"args": ["--api-key=abc"]}, {"args": ["--token", "abc=def"]},
                         {"args": ["-e", "DB_PASSWORD=abc"]}, {"url": "https://x.example/mcp?api_key=abc"},
                         {"url": "https://me:abc@x.example/mcp"}, {"env": {"NOTE": "github_pat_" + "a" * 20}}):
            self.assertEqual(len(secret_findings({"x": settings})), 1, settings)

    def test_a_reference_alone_is_no_secret(self):
        for settings in ({"env": {"API_KEY": "${API_KEY}"}, "headers": {"Authorization": "Basic ${LOGIN}"}}, {"env": None, "args": None},
                         {"args": ["--token", "${API_KEY}"]}, {"url": "https://x.example/mcp?key=${KEY}"}, {"env": {"LANG": "en"}}):
            self.assertEqual(secret_findings({"x": settings}), [], settings)

    def test_an_empty_default_is_reported_because_it_hides_the_warning(self):
        servers = {"x": {"headers": {"Authorization": "Bearer ${GITHUB_PAT:-}"}}}
        self.assertEqual(servers_for({"mcpServers": servers}, {}, {})["x"].missing, ())  # so nobody would be told
        self.assertIn("empty default", secret_findings(servers)[0])

    def test_every_variable_is_explained_in_the_example_file(self):
        text = (PROJECT / "servers" / "variables.example").read_text(encoding="utf-8")
        named = variables_in(TEAM["mcpServers"])
        self.assertEqual(named, {"GITHUB_PAT": False, "LARKWAY_PYTHON": True})
        self.assertEqual(set(documented(text)), set(named))
        self.assertTrue(all(documented(text).values()))


class SessionTest(Fresh):
    def test_the_tools_of_all_servers_are_on_one_list(self):
        names = [tool["name"] for tool in self.priya.tools()]
        self.assertEqual(len(names), len(TOOLS) + len(issue_tracker.TOOLS) + 1)
        for name in ("mcp__claims__analyze_document", "mcp__github__issue_read", "mcp__data-model__describe_table"):
            self.assertIn(name, names)
        self.assertEqual(self.priya.tools()[0], TOOLS[0] | {"name": f"mcp__claims__{TOOLS[0]['name']}"})  # only the name is new
        self.assertEqual(pulls(SYSTEM, [tool for _, tool in self.priya.owner.values()]), [])

    def test_a_server_that_fails_leaves_the_others_working(self):
        session = Session(servers_for(TEAM, {}, ENV["Lena"]), start)
        self.assertEqual((list(session.servers), list(session.failed)), (["claims"], ["github"]))
        self.assertIn("2000", json.dumps(read_result(session.call_tool("mcp__claims__extract_coverage_terms",
                                                                      {"policy_id": "LT-204", "cover": "baggage"}))))
        self.assertTrue(session.call_tool("mcp__github__search_issues", {"query": "payout letter"})["isError"])

    def test_a_wrong_call_is_an_error_and_never_a_crash(self):
        for name, args in (("extract_coverage_terms", {"policy_id": "LT-204", "cover": "baggage"}), ("mcp__data-model__describe_table", {}),
                           ("mcp__claims__verify_claim_against_policy", {"claim_id": None}), ("mcp__github__search_issues", None),
                           ("mcp__github__search_issues", {"query": None}), ("mcp__github__issue_read", {"issue_number": None}),
                           ("mcp__github__search_issues", {"query": "payout letter", "owner": "larkway", "repo": "website"})):
            self.assertTrue(self.lena.call_tool(name, args)["isError"], (name, args))

    def test_the_same_question_gets_the_same_tool_for_everyone(self):
        before = [outcome(ask(self.client, Session(servers_for({}, home, ENV[name]), start), QUESTION["ask"]), QUESTION["needs"])
                  for name, home in OLD_HOMES.items()]
        self.assertEqual(before, ["extract_coverage_terms: answered", "analyze_content: no answer in it", "no tool for it"])
        for session in (self.priya, self.lena):
            self.assertEqual(outcome(ask(self.client, session, QUESTION["ask"]), QUESTION["needs"]), "extract_coverage_terms: answered")


class CatalogTest(Fresh):
    def test_the_catalog_says_what_the_tool_says(self):
        policies = json.loads(read_resource(CATALOG))["policies"]
        self.assertEqual({p["policy_id"] for p in policies}, set(store.POLICIES))
        for policy in policies:
            for cover in ("medical", "baggage", "cancellation", "delay"):
                result = self.lena.call_tool("mcp__claims__extract_coverage_terms", {"policy_id": policy["policy_id"], "cover": cover})
                self.assertEqual(cover not in policy["covers"], result["isError"])
                for field, value in policy["covers"].get(cover, {}).items():
                    self.assertEqual(read_result(result)[field], value)

    def test_one_read_replaces_a_look_up_per_claim(self):
        store.READS.clear()
        run = ask(self.client, self.lena, MORNING_REQUEST)
        self.assertEqual((len(run.calls), len(store.READS)), (len(MORNING), len(MORNING)))  # each look-up opens a policy
        store.READS.clear()
        with_copy = ask(self.client, self.lena, MORNING_REQUEST, ("claims", CATALOG))
        self.assertEqual((with_copy.calls, store.READS), ([], list(store.POLICIES)))  # each policy once
        for answer in (run.answer, with_copy.answer):
            self.assertEqual(verdicts(answer), {claim: label for claim, *_, label in MORNING})

    def test_the_labels_are_what_the_policies_say(self):
        for claim, policy, cover, amount, label in MORNING:
            self.assertEqual(verdict(documents.policy_terms(policy)["covers"].get(cover), amount), label, claim)

    def test_a_copy_stays_as_it_was_and_the_tool_does_not(self):
        copy = read_resource(CATALOG)
        documents.amend("LT-211", "delay: up to $200", "delay: up to $300")
        now = read_result(self.lena.call_tool("mcp__claims__extract_coverage_terms", {"policy_id": "LT-211", "cover": "delay"}))
        self.assertEqual((now["limit"], now["source_quote"][:31]), (300, "Section 4, delay: up to $300 pe"))
        self.assertNotEqual(read_resource(CATALOG), copy)  # who reads it again gets the new limit
        self.assertRaises(ValueError, documents.amend, "LT-211", "up to $", "from $")  # four places: which one is meant?
        store.reset()
        self.assertEqual(read_resource(CATALOG), copy)

    def test_there_is_no_other_resource_and_no_other_server_has_it(self):
        for uri in ("policy://claims", "", None):
            self.assertRaises(LookupError, read_resource, uri)
        self.assertRaises(LookupError, self.priya.read, "github", CATALOG)
        self.assertRaises(LookupError, self.lena.read, "data-model", CATALOG)

    def test_the_catalog_names_no_customer(self):
        text = read_resource(CATALOG) + json.dumps(claims_server.RESOURCES)
        self.assertFalse([c["name"] for c in store.CUSTOMERS.values() if c["name"] in text or c["email"] in text])


class CommunityServerTest(Fresh):
    def test_our_own_search_misses_what_is_on_the_next_page(self):
        self.assertEqual(find_issue("payout letter deductible")["total"], 0)
        self.assertTrue(find_issue("payout letter")["matches"][0]["pull_request"])  # and it takes a pull request for an issue
        found = read_result(self.lena.call_tool("mcp__github__search_issues", {"query": "payout letter deductible"}))
        self.assertEqual([item["number"] for item in found["items"]], [7])

    def test_our_server_offers_nothing_that_github_has(self):
        ours, theirs = ({tool["name"] for tool in tools} for tools in (TOOLS, issue_tracker.TOOLS))
        self.assertFalse(ours & theirs)
        self.assertFalse([name for name in ours if "issue" in name or "pull" in name])

    def test_the_old_and_the_new_server_get_the_same_question(self):
        old = Session(servers_for({}, OLD_HOMES["Priya"], ENV["Priya"]), start)
        self.assertNotIn("tomas", came_back(ask(self.client, old, ISSUE_QUESTION["ask"])))
        self.assertIn("tomas", came_back(ask(self.client, self.priya, ISSUE_QUESTION["ask"])))

    def test_the_team_file_asks_github_only_for_reading_issues(self):
        self.assertTrue(TEAM["mcpServers"]["github"]["url"].endswith("/x/issues/readonly"))
        self.assertIn(TEAM["mcpServers"]["github"]["url"], SERVERS)



class BesideGrepTest(Fresh):
    def test_the_search_tool_says_what_grep_cannot_see_and_stays_a_contract(self):
        served = {tool["name"]: tool["description"] for tool in claims_server.SERVED}
        self.assertIn("Grep", served["query_document_index"].split("\n")[0])  # in PURPOSE, the part a search reads first
        returns = next(line for line in served["query_document_index"].split("\n") if line.startswith("RETURNS: "))
        self.assertIn("retrieve_internal_document", returns)  # what Claude does with a match: open it by its document_id
        self.assertEqual([name for name in served if served[name] != next(t["description"] for t in TOOLS if t["name"] == name)],
                         ["query_document_index"])
        self.assertEqual(check_tools(claims_server.SERVED, call_tool), [])
        self.assertTrue(all(len(text) <= 4096 for text in [*served.values(), claims_server.INSTRUCTIONS]))  # Claude Code cuts longer ones

    def test_with_the_new_text_the_search_tool_is_chosen_over_grep(self):
        before = Session(servers_for(TEAM, {}, LENA), start_with_first_texts)
        for session, tool, found in ((before, "Grep", False), (self.lena, "mcp__claims__query_document_index", True)):
            run = in_claude_code(self.client, session, GREP_QUESTION["ask"])
            self.assertEqual([call.name for call in run.calls], [tool])
            self.assertEqual(all(word in came_back(run) for word in GREP_QUESTION["needs"]), found)
        self.assertIn("Grep", self.client.requests[0]["tools"][0]["name"])  # Claude Code's own tools come first


if __name__ == "__main__":
    unittest.main()
