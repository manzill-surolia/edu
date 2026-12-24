"""One sign is enough for a plan, plan mode refuses every edit until a yes, and the plan is the measure afterwards."""

import itertools
import re
import unittest
from unittest.mock import patch

from backend import store
from claude_code.files import PROJECT, in_git
from claude_code.tools import copy_of_the_shop
from claude_env import ScriptedClient, reply, text, tool_use
from commands import run_a_command
from demo.kofis_day import results
from demo.monday import LATER, SCRIPT, START_WITH_CARD, YES
from planning.look import loose_ends, names, needs_package, shared_values, touched, used_together, without_test
from planning.plan_mode import PLAN_TOOLS, PlanSession
from planning.start_a_ticket import MAX_PLANS, MOMENT_PLAN, Review, changed, check, choose, edit_now, one_step, request

SHOP = copy_of_the_shop()
PAYMENT = "src/checkout/payment/"
CARD = PAYMENT + "card.ts"


def ask(number: str) -> str:
    return request(store.ticket(number), choose(store.ticket(number), SHOP))


def plan(number: str, script=SCRIPT, **more) -> PlanSession:
    """A session in plan mode with one ticket. The last answer is in .answer, the review in .review."""
    start = choose(store.ticket(number), SHOP)
    more = {"must": start.files, "what": "files", "yes": YES, "say": lambda line: None} | more
    talk = PlanSession(in_git(), client=ScriptedClient(script), review=Review(**more))
    talk.answer = talk.start(ask(number))
    return talk


def call(name: str, **given):
    return tool_use(f"toolu_{name}_{len(str(given))}", name, given)


class ChooseTest(unittest.TestCase):
    def test_the_four_tickets_start_as_the_team_would_start_them(self):
        starts = {number: choose(store.ticket(number), SHOP) for number in store.TICKETS}
        self.assertEqual({number: (s.mode, s.explore, len(s.files)) for number, s in starts.items()}, {
            "QB-251": ("direct", False, 1), "QB-252": ("plan", False, 6), "QB-253": ("plan", False, 6), "QB-254": ("plan", True, 8)})

    def test_each_sign_alone_is_enough_and_without_one_a_plan_is_not_needed(self):
        small = {"id": "T", "in": "src/a.ts", "ways": [], "tried": ""}
        files = {"src/a.ts": "export function a() {}\n", "src/b.ts": 'import moment from "moment";\n', "src/c.ts": 'import moment from "moment-timezone";\n'}
        self.assertEqual(choose(small, files).mode, "direct")
        for ticket, code in (
            (small | {"ways": ["one", "two"]}, files),
            (small | {"tried": "the basket was empty afterwards"}, files),
            (small | {"in": "src/*"}, {f"src/{n}.ts": "" for n in range(5)}),
            (small | {"in": "src/*"}, {"src/a.ts": "state.ok = true;", "src/b.ts": "if (state.ok) {}"}),
            ({"id": "T", "imports": "moment", "ways": [], "tried": ""}, files),
        ):
            self.assertEqual(choose(ticket, code).mode, "plan", ticket)
        self.assertEqual(choose(small | {"ways": ["the only one"]}, files).mode, "direct")

    def test_a_ticket_without_a_place_is_an_error_and_not_a_small_one(self):
        for ticket in ({"in": "src/basket/*"}, {"in": "src/checkout/DeliveryDay.test.tsx"}, {"imports": "luxon"}):
            self.assertRaises(ValueError, choose, {"id": "T", "ways": [], "tried": "", **ticket}, SHOP)
        for number in ("QB-999", "", None):
            self.assertRaises(ValueError, store.ticket, number)


class LookTest(unittest.TestCase):
    def test_a_file_can_need_a_package_through_another_file(self):
        how = needs_package(SHOP, "moment")
        self.assertEqual(how["src/shared/dates.ts"], "directly")
        self.assertEqual(how["src/shared/warehouse.ts"], "with moment-timezone")
        self.assertEqual([p for p, h in how.items() if h == "through dates.ts"], ["src/orders/OrderCard.tsx", "src/orders/ReturnNote.tsx"])
        two_away = {"src/a.ts": 'import { b } from "./b";', "src/b.ts": 'import { c } from "./c";', "src/c.ts": 'import m from "moment";',
                    "src/d.ts": 'import m from "momentum"; // from "moment"'}
        self.assertEqual(set(needs_package(two_away, "moment")), {"src/a.ts", "src/b.ts", "src/c.ts"})

    def test_who_writes_and_who_reads(self):
        found = shared_values({"a": "state.x = 1; // state.y = 2", "b": "state.x -= 1;", "c": "if (state.x === 1 && state.z <= 0) {}", "d": "/* state.x */"})
        self.assertEqual(found, {"x": ({"a", "b"}, {"b", "c"}), "z": (set(), {"c"})})

    def test_the_table_in_the_folder_of_the_checkout_is_true(self):
        page = (PROJECT / "src/checkout/README.md").read_text(encoding="utf-8")
        # Each row of the table: a value, the files that write it, the files that read it (names in backticks, under PAYMENT).
        table = {}
        for name, writes, reads in re.findall(r"^\| `(\w+)` \| (.+?) \| (.+?) \|$", page, re.M):
            writers = {PAYMENT + f for f in re.findall(r"`([^`]+)`", writes)}
            readers = {PAYMENT + f for f in re.findall(r"`([^`]+)`", reads)}
            table[name] = (writers, readers)
        payment = {path: code for path, code in SHOP.items() if path.startswith(PAYMENT)}
        found = shared_values(payment)
        self.assertEqual(table, {name: found[name] for name in used_together(payment)})

    def test_a_loose_end_is_a_lost_writer_or_a_missing_file(self):
        before = {"src/a.ts": "state.x = 1;", "src/b.ts": "if (state.x) {}", "src/c.ts": 'import { a } from "./a";'}
        self.assertEqual(loose_ends(before, before), [])
        self.assertEqual(loose_ends(before, before | {"src/a.ts": "return 1;"}), ["x is still read in b.ts, and a.ts no longer writes it"])
        self.assertEqual(loose_ends(before, before | {"src/a.ts": "return 1;", "src/b.ts": "return 2;"}), [])
        gone = {path: code for path, code in before.items() if path != "src/a.ts"}
        self.assertIn("c.ts imports ./a, and there is no such file", loose_ends(before, gone))

    def test_a_name_in_a_plan_is_a_whole_name(self):
        for text_, word, found in (("`src/x/gift-card.ts`", "src/x/card.ts", False), ("card.test.ts", "card.ts", False), ("card.tsx", "card.ts", False),
                                   ("- src/x/card.ts: new", "src/x/card.ts", True), ("change card.ts.", "src/x/card.ts", True), ("", "card.ts", False),
                                   ("`isExpiredNow`", "isExpired", False), ("isExpired()", "isExpired", True)):
            self.assertEqual(names(text_, word), found, (text_, word))

    def test_only_a_call_in_a_test_counts_as_a_test(self):
        files = {"src/a.ts": "export function a() {}\nexport async function b() {}\nexport function C() {}\nfunction d() {}\n",
                 "src/a.test.tsx": 'test("a problem with b", () => { render(<C />); a(); });'}
        self.assertEqual(without_test(files, ["src/a.ts"]), ["b"])


class EditNowTest(unittest.TestCase):
    def test_the_quick_edit_leaves_two_readers_alone(self):
        talk, _ = edit_now(ScriptedClient(SCRIPT), ask("QB-252") + "\n\n" + START_WITH_CARD)
        self.assertEqual(changed(SHOP, talk.files), [CARD])
        self.assertEqual([line.split()[0] for line in loose_ends(SHOP, talk.files)], ["cardOk", "cardType"])

    def test_the_small_ticket_is_one_function_and_its_test(self):
        talk, _ = edit_now(ScriptedClient(SCRIPT), ask("QB-251"))
        self.assertEqual(changed(SHOP, talk.files), ["src/checkout/DeliveryDay.test.tsx", "src/checkout/DeliveryDay.tsx"])
        before, after = (files["src/checkout/DeliveryDay.tsx"].splitlines() for files in (SHOP, talk.files))
        self.assertEqual([line for line in after if line not in before], ['  if (!day) return "As soon as possible";'])


class PlanModeTest(unittest.TestCase):
    def test_no_file_changes_before_the_yes_and_the_plan_covers_what_changes_after_it(self):
        seen = []

        def review(plan_):
            seen.append(changed(SHOP, talk.files))
            return checked(plan_)

        checked = Review(touched(store.ticket("QB-252"), SHOP), "files", YES, say=lambda line: None)
        talk = PlanSession(in_git(), client=ScriptedClient(SCRIPT), review=review)
        talk.start(ask("QB-252"))
        self.assertEqual(seen, [[], []])
        self.assertIn(("Edit", CARD, "denied"), talk.calls)
        self.assertEqual(check(talk.plans[-1], SHOP, talk.files), [])
        self.assertNotIn(PAYMENT + "state.ts", talk.files)
        self.assertEqual(talk.files[PAYMENT + "PaymentForm.test.tsx"], SHOP[PAYMENT + "PaymentForm.test.tsx"])
        bad = [(name, given) for name, given, _, wrong in results(talk.messages[2:]) if wrong]
        self.assertEqual([name for name, _ in bad], ["Edit", "ExitPlanMode"])  # the refused edit and the first plan, nothing else

    def test_the_first_plan_has_a_hole_and_the_answer_names_it(self):
        talk = plan("QB-252")
        self.assertFalse(names(talk.plans[0], PAYMENT + "gift-card.ts"))
        answers = [content for name, _, content, _ in results(talk.messages[2:]) if name == "ExitPlanMode"]
        self.assertEqual(answers, [f"No, keep planning. The plan says nothing about {PAYMENT}gift-card.ts.", YES])

    def test_no_kind_of_edit_gets_through_while_planning(self):
        tries = [call("Edit", file_path=CARD, old_string="void", new_string="x"), call("Write", file_path=CARD, content=""), call("Write"),
                 call("Bash", command=f"rm {CARD}"), call("Bash", command=f"mv {CARD} src/x.ts"), call("ExitPlanMode"), call("ExitPlanMode", plan=" "),
                 call("ExitPlanMode", plan=None), call("Agent", prompt="Read all", subagent_type="general-purpose"), call("Agent", prompt="", subagent_type="Explore")]
        talk = plan("QB-252", [reply("tool_use", *tries), reply("end_turn", text("Done."))])
        self.assertEqual(talk.files, SHOP)
        self.assertEqual((talk.plans, talk.planning, len(talk.client.requests)), ([], True, 2))
        self.assertTrue(all(result["is_error"] for result in talk.messages[-2]["content"]))

    def test_a_shell_command_that_the_settings_allow_is_not_stopped(self):
        # Claude Code 2.1.357 does the same: with an allow rule for rm, a file is gone while plan mode is on.
        script = lambda: [reply("tool_use", call("Bash", command=f"rm {CARD}")), reply("end_turn", text("Done."))]
        self.assertIn(CARD, plan("QB-252", script()).files)
        with patch.object(run_a_command, "RULES", {"allow": ["Bash(rm *)", "Edit"], "deny": []}):
            self.assertNotIn(CARD, plan("QB-252", script()).files)
            edit = [reply("tool_use", call("Edit", file_path=CARD, old_string="void", new_string="x")), reply("end_turn", text("Done."))]
            self.assertEqual(plan("QB-252", edit).files, SHOP)  # an allow rule for Edit doesn't help Claude here

    def test_a_person_steps_in_when_no_plan_is_complete(self):
        bad = reply("tool_use", call("ExitPlanMode", plan="- Way A: rewrite card.ts"))
        talk = plan("QB-252", itertools.chain([bad] * MAX_PLANS, [reply("end_turn", text("All right."))]))
        self.assertIn("Stop here", talk.messages[-2]["content"][0]["content"])
        self.assertEqual((talk.planning, talk.files), (True, SHOP))

    def test_a_session_that_is_cut_off_changes_nothing_and_says_so(self):
        for reason in ("max_tokens", "refusal"):
            talk = plan("QB-252", [reply(reason, text("Way"), call("Write", file_path=CARD, content=""))])
            self.assertEqual((talk.answer, talk.files, talk.plans), (f"[stopped early: {reason}]", SHOP, []))
        self.assertEqual(check("", SHOP, SHOP), ["nothing has changed"])

    def test_the_tools_stay_the_same_before_and_after_the_yes(self):
        talk = plan("QB-252")
        self.assertTrue(all(request_["tools"] == PLAN_TOOLS for request_ in talk.client.requests))
        self.assertTrue(talk.show("Another plan")[1])
        self.assertEqual(len(talk.plans), 2)


class ExploreTest(unittest.TestCase):
    def test_what_the_subagent_reads_stays_with_the_subagent(self):
        functions = without_test(SHOP, touched(store.ticket("QB-254"), SHOP))
        talk = plan("QB-254", must=functions, what="functions", yes=LATER, start_now=False)
        self.assertIn("atob(middle)", str(talk.forks))
        self.assertNotIn("atob(middle)", str(talk.messages))
        self.assertNotIn("QB-254", str(talk.forks))  # it doesn't see the conversation, so its prompt says everything
        self.assertEqual(len(functions), 14)
        self.assertTrue(all(names(talk.plans[-1], name) for name in functions))
        self.assertEqual((talk.planning, talk.files), (True, SHOP))  # a good plan for tomorrow is no yes

    def test_the_subagent_has_no_edit_and_can_not_end_plan_mode(self):
        for name in ("Edit", "Write", "ExitPlanMode", "Agent"):
            script = [reply("tool_use", call("Agent", prompt="Look", subagent_type="Explore", description="Look")),
                      reply("tool_use", call(name, file_path=CARD, content="", plan="Way A", prompt="x", subagent_type="Explore")),
                      reply("end_turn", text("I could not.")), reply("end_turn", text("Done."))]
            talk = plan("QB-252", script)
            self.assertEqual(talk.forks[0][2]["content"][0]["content"], f"No such tool available: {name}.")
            self.assertEqual((talk.planning, talk.plans, talk.files), (True, [], SHOP))


class MomentPlanTest(unittest.TestCase):
    def test_the_plan_in_git_names_every_file_once_and_the_wrapper_comes_first(self):
        steps = [one_step(MOMENT_PLAN, number)[1] for number in (1, 2, 3)]
        how = needs_package(SHOP, "moment")
        for path, kind in how.items():
            if not kind.startswith("through"):  # the pages behind the wrapper don't change
                self.assertEqual(sum(names(step, path) for step in steps), 1, path)
        self.assertTrue(names(steps[0], "src/shared/dates.ts"))
        self.assertTrue(names(steps[2], "src/shared/warehouse.ts"))
        for path in re.findall(r"`(src/[\w./-]+)`", (PROJECT / MOMENT_PLAN).read_text(encoding="utf-8")):
            self.assertIn(path, SHOP)
        self.assertRaises(ValueError, one_step, MOMENT_PLAN, 4)

    def test_step_1_changes_the_wrapper_and_three_files_are_free_of_moment(self):
        whole, step = one_step(MOMENT_PLAN, 1)
        self.assertNotIn("<!--", whole)
        talk, _ = edit_now(ScriptedClient(SCRIPT), f"Do step 1 of this plan and nothing else.\n\n{whole}")
        self.assertEqual((changed(SHOP, talk.files), check(step, SHOP, talk.files)), (["src/shared/dates.ts"], []))
        self.assertEqual(set(needs_package(talk.files, "moment")), {"src/orders/OrderMonth.tsx", "src/components/NewBadge.tsx", "src/shared/warehouse.ts"})
        self.assertEqual(check(step, SHOP, talk.files | {CARD: ""})[0], f"{CARD} changed, and the plan doesn't name it")


if __name__ == "__main__":
    unittest.main()
