"""C2.4: all cases can pass and the function can still be wrong. The real forms show it."""

import unittest

from checks.run_code import load, load_cases, run_cases
from demo.signup_session import version
from signup.import_forms import doubts, import_forms, load_forms

FORMS = load_forms()
FORM = {"dateOfBirth": "04/07/2012", "email": " mia@example.com", "name": "Mia "}
GOOD = {"dateOfBirth": "2012-07-04", "email": "mia@example.com", "name": "Mia"}


def counts(code: str) -> list[int]:
    return [len(names) for names in import_forms(load(code), FORMS).values()]  # clean, ask again, wrong


class ImportTest(unittest.TestCase):
    def test_before_and_after(self):
        self.assertEqual(counts(version("sentence_2")), [3, 0, 5])
        self.assertEqual(counts(version("examples_2")), [3, 5, 0])

    def test_a_repair_for_the_one_case_passes_all_cases_and_fails_on_a_real_form(self):
        only_the_month = version("examples_1").replace("1 <= int(found[1]) <= 31", "1 <= int(found[1]) <= 31 and int(found[2]) <= 12")
        function = load(only_the_month)
        self.assertEqual([r.number for r in run_cases(function, load_cases()) if r.differs], [])
        wrong = import_forms(function, FORMS)["wrong"]
        self.assertEqual(wrong[0], "Sofia Rossi: 31/02/2010 became 2010-02-31, not the day that was typed")
        self.assertEqual(len(wrong), 2)  # 31/02/2010 and 30/02/2001


class DoubtsTest(unittest.TestCase):
    def test_a_good_record_raises_no_doubt(self):
        self.assertEqual(doubts(FORM, GOOD), [])
        self.assertEqual(doubts(FORM, GOOD | {"errors": []}), [])
        self.assertEqual(doubts(FORM | {"email": "Mia@Example.com"}, GOOD), [])
        self.assertEqual(doubts({"email": None}, {}), [])

    def test_what_can_not_be_right_is_found(self):
        for change, words in (
            ({"dateOfBirth": "2012-04-07"}, "not the day that was typed"),  # day and month changed places
            ({"dateOfBirth": "04/07/2012"}, "not the day that was typed"),
            ({"name": "Mia "}, "name is 'Mia '"),
            ({"email": "mia@example"}, "was saved as a good address"),
            ({"name": "MIA"}, "Mia became MIA"),
            ({"email": "someone.else@example.com"}, "became someone.else@example.com"),
            ({"email": None}, "gone without an error"),
            ({"email": None, "name": None, "errors": ["Invalid email format"]}, "gone without an error"),
            ({"errors": "Invalid email format"}, "errors is"),
        ):
            with self.subTest(change):
                self.assertIn(words, "; ".join(doubts(FORM, GOOD | change)))

    def test_no_record_at_all(self):
        self.assertIn("no record, ValueError", doubts(FORM, ValueError("no"))[0])
        self.assertIn("no record, but None", doubts(FORM, None)[0])


if __name__ == "__main__":
    unittest.main()
