"""C5.4: the cause of a failure, and the fix that goes with it."""

import json
import unittest
from types import SimpleNamespace

from demo.pretend_api import errored, succeeded
from recovery.causes import CUT_OFF, FIX, INVALID, MORE_ROOM, PERSON, SAME, SERVER_ERROR, SERVER_ERRORS, TOO_LONG, judge
from recovery.request import ROOM
from tests.helpers import retry, small_night

GOOD = json.dumps({"code": "def test_it():\n    assert True\n"})


def cause(result, tokens=100, window=4000) -> str:
    return judge(result, lambda: tokens, window).cause


class CausesTest(unittest.TestCase):
    def test_one_error_type_two_causes_and_the_token_count_tells_them_apart(self):
        for words in ("prompt is too long: 4543 tokens > 4000 maximum", "the words of this message have changed"):
            self.assertEqual(cause(errored("invalid_request_error", words), tokens=4543), TOO_LONG)
        self.assertEqual(cause(errored("invalid_request_error", "this label is too long"), tokens=300), INVALID)

    def test_the_count_is_an_estimate_and_can_be_refused(self):
        self.assertEqual(cause(errored("invalid_request_error", "?"), tokens=3950), TOO_LONG)  # just under the window
        self.assertEqual(cause(errored("invalid_request_error", "?"), tokens=None), INVALID)

    def test_the_same_again_only_when_nothing_was_wrong_with_the_request(self):
        for kind in SERVER_ERRORS:
            self.assertEqual(FIX[cause(errored(kind, "?"))], SAME)
        self.assertEqual(FIX[cause(SimpleNamespace(type="expired"))], SAME)
        for result in (SimpleNamespace(type="canceled"), succeeded("", "refusal"), errored("billing_error", "?"),
                       errored("not_found_error", "?"), errored("invalid_request_error", "?")):
            self.assertEqual(FIX.get(cause(result), PERSON), PERSON)

    def test_succeeded_is_not_enough(self):
        self.assertEqual(cause(succeeded(GOOD)), "")
        self.assertEqual(cause(succeeded(GOOD, "max_tokens")), CUT_OFF)
        self.assertEqual(cause(succeeded(GOOD, "model_context_window_exceeded")), TOO_LONG)
        for answer in ("", "no JSON", "[]", "null", '{"code": null}', '{"code": ""}', '{"code": "def test(:"}', '{"code": "x = 1"}'):
            self.assertNotEqual(cause(succeeded(answer)), "", answer)

    def test_more_max_tokens_is_for_a_cut_off_answer_only(self):
        api, night = small_night(1005, 1064, trouble={"pr-1005": ["max_tokens", "max_tokens"]})
        self.assertEqual(FIX[CUT_OFF], MORE_ROOM)
        rooms = {r["custom_id"]: r["params"]["max_tokens"] for r in night.next_batch().requests}
        self.assertEqual(rooms.pop("pr-1005"), 2 * ROOM)
        self.assertEqual(set(rooms.values()), {ROOM})  # the chunks of 1064, which was too long
        retry(api, night)
        self.assertEqual(night.next_batch().requests[0]["params"]["max_tokens"], 4 * ROOM)

    def test_after_three_tries_a_person_looks(self):
        api, night = small_night(1012, trouble={"pr-1012": ["api_error", "expired", "overloaded_error"]})
        retry(api, night)
        retry(api, night)
        plan = night.next_batch()
        self.assertEqual(plan.requests, [])
        self.assertIn(f"3 tries, the last one: {SERVER_ERROR}", plan.person[1012])


if __name__ == "__main__":
    unittest.main()
