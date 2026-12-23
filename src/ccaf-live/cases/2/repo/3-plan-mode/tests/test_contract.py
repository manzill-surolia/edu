"""C2.3: after a phase all 12 routes keep their promises, and the check can't be fooled by code that only looks right."""

import unittest

from checks.contract import broken_promises, check_phase, read_routes
from choose.survey import load_shop
from demo.migration_session import PLAN_2, files_in

USERS, APP = "src/api/users.js", "src/app.js"


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.old = load_shop()
        self.new = self.old | files_in("phase-1")
        self.phase = PLAN_2["phases"][0]

    def change(self, file: str, old: str, new: str) -> None:
        self.assertIn(old, self.new[file])
        self.new[file] = self.new[file].replace(old, new, 1)

    def finds(self, words: str) -> None:
        findings = check_phase(self.old, self.new, self.phase)
        self.assertTrue(any(words in finding for finding in findings), findings)

    def test_one_file_edited_without_a_plan_breaks_two_promises(self):
        tried = self.old | files_in("direct")
        self.assertEqual(broken_promises(read_routes(self.old), read_routes(tried)),
                         [f"{verb} /users/:id: error answers came from the shared handler, now from the route itself" for verb in ("GET", "PATCH")])

    def test_phase_1_of_the_plan_breaks_none(self):
        self.assertEqual(check_phase(self.old, self.new, self.phase), [])
        self.assertEqual([r.framework for r in read_routes(self.new).values()].count("fastify"), 4)

    def test_a_guard_that_is_gone_or_commented_out_is_found(self):
        guard = "{ preHandler: authenticate.forFastify }, "
        self.change(USERS, guard, "/* " + guard + " */ ")
        self.finds("GET /users/:id: was for signed-in customers, now for anyone")

    def test_a_route_that_app_js_no_longer_uses_is_found(self):
        self.change(APP, 'app.register(require("./api/users"));', '// app.register(require("./api/users"));')
        self.finds("app.js no longer uses src/api/users.js")

    def test_an_error_answered_in_a_helper_is_found(self):
        self.change(USERS, 'throw notFound("No such user")', "return { success: false }")
        self.finds("GET /users/:id: error answers came from the shared handler, now from the route itself")

    def test_a_missing_or_a_new_error_handler_is_found(self):
        self.change(APP, "app.setErrorHandler(errorHandler.forFastify);", "app.setErrorHandler((err, request, reply) => reply.send(err));")
        self.finds("GET /users/:id: error answers came from the shared handler, now from the framework")

    def test_routes_that_wait_for_their_turn_are_checked_too(self):
        self.change(APP, "old.use(errorHandler.forExpress);", "")
        self.finds("GET /orders: error answers came from the shared handler, now from the framework")

    def test_other_ways_to_write_a_route_are_read(self):
        self.change(USERS, 'server.get("/users/:id", {', 'server.route({ method: "GET", url: "/users/:id",')
        self.change(APP, 'app.register(require("./api/users"));', 'const users = require("./api/users");\napp.register(users);')
        self.assertEqual(check_phase(self.old, self.new, self.phase), [])

    def test_changes_outside_the_phase_and_changed_tests_are_found(self):
        self.new["src/api/orders.js"] += "\n"
        self.new["src/api/users.test.js"] = ""
        self.finds("src/api/orders.js: changed, but it isn't in this phase")
        self.finds("src/api/users.test.js: changed, but it isn't in this phase")

    def test_a_phase_that_did_nothing_is_not_done(self):
        self.new = dict(self.old)
        self.finds("POST /login: still on Express")
        self.assertEqual(check_phase(self.old, self.new, self.phase, moves=False), [])  # a wrapper may leave them there

    def test_a_package_that_nobody_listed_is_found(self):
        self.new["package.json"] = self.old["package.json"]
        self.finds("package.json doesn't list fastify")
        self.new["package.json"] = "[]"
        self.finds("package.json is not a JSON object")


if __name__ == "__main__":
    unittest.main()
